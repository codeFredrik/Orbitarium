"""
Tests for the domain configuration loader (app/domain.py):
- every config/domain.*.yaml loads and validates against the shared schema
- rejects a config missing a required field
- enforces exactly two facets
- honors the DOMAIN_FILE environment variable
- the Orbitarium config keeps citation rules and drops history branding
"""

import yaml
import pytest

from app.config import settings
from app.domain import (
    DomainConfig,
    DomainConfigError,
    get_domain,
    load_domain,
    resolve_domain_path,
)

CONFIG_DIR = settings.CONFIG_DIR
DOMAIN_CONFIGS = sorted(CONFIG_DIR.glob("domain.*.yaml"))
DOMAIN_IDS = [path.stem for path in DOMAIN_CONFIGS]

HISTORY_CONFIG = CONFIG_DIR / "domain.history.yaml"
ORBITARIUM_CONFIG = CONFIG_DIR / "domain.orbitarium.yaml"

FORBIDDEN_HISTORY_WORDS = ("chronicle", "annals", "chronicler")


def _raw_config(path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _iter_strings(value):
    """Yield every scalar string anywhere in a parsed YAML structure."""
    if isinstance(value, dict):
        for nested in value.values():
            yield from _iter_strings(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from _iter_strings(nested)
    elif isinstance(value, str):
        yield value


@pytest.mark.parametrize("config_path", DOMAIN_CONFIGS, ids=DOMAIN_IDS)
def test_every_domain_config_loads_and_validates(config_path):
    """Every domain.*.yaml in config/ must satisfy the shared schema."""
    domain = load_domain(config_path)

    assert isinstance(domain, DomainConfig)
    assert domain.app.name.strip()
    assert domain.app.tagline.strip()
    assert domain.persona_prompt.strip()
    assert domain.rewrite_prompt.strip()
    assert domain.refusal_off_topic.strip()
    assert domain.refusal_ungrounded.strip()
    assert domain.refusal_service_down.strip()
    assert domain.off_topic_keywords
    assert domain.starter_questions
    assert domain.context_header.strip()
    assert domain.context_answer_instruction.strip()


def test_domain_configs_are_discovered():
    names = {path.name for path in DOMAIN_CONFIGS}
    assert "domain.history.yaml" in names
    assert "domain.orbitarium.yaml" in names


@pytest.mark.parametrize("config_path", DOMAIN_CONFIGS, ids=DOMAIN_IDS)
def test_facets_have_exactly_two_entries(config_path):
    domain = load_domain(config_path)
    assert len(domain.facets) == 2
    assert len({facet.key for facet in domain.facets}) == 2
    assert len({facet.metadata_field for facet in domain.facets}) == 2
    for facet in domain.facets:
        assert facet.key == facet.metadata_field
        assert facet.label.strip()
        assert facet.values


def test_history_config_content():
    domain = load_domain(HISTORY_CONFIG)
    assert domain.app.name == "Chronicle"
    assert domain.persona_prompt.startswith("You are Chronicle")
    assert domain.refusal_service_down == "The archives are resting, return shortly."
    assert len(domain.off_topic_keywords) == 17
    assert len(domain.starter_questions) >= 5
    assert [facet.metadata_field for facet in domain.facets] == ["era", "region"]


def test_default_domain_is_orbitarium():
    # The project defaults to Orbitarium; history stays selectable via DOMAIN_FILE.
    assert resolve_domain_path() == ORBITARIUM_CONFIG
    assert load_domain(HISTORY_CONFIG).app.name == "Chronicle"


def test_orbitarium_persona_mandates_inline_citations():
    domain = load_domain(ORBITARIUM_CONFIG)
    assert domain.app.name == "Orbitarium"
    assert "[1]" in domain.persona_prompt
    assert "[1][2]" in domain.persona_prompt
    assert "[1]" in domain.context_answer_instruction


def test_orbitarium_has_no_history_branding():
    raw = _raw_config(ORBITARIUM_CONFIG)
    all_text = "\n".join(_iter_strings(raw)).lower()
    for word in FORBIDDEN_HISTORY_WORDS:
        assert word not in all_text, f"Orbitarium config still contains {word!r}"


def test_orbitarium_facets_cover_category_and_agency():
    domain = load_domain(ORBITARIUM_CONFIG)
    assert [facet.key for facet in domain.facets] == ["category", "agency"]

    by_key = {facet.key: facet for facet in domain.facets}
    category_values = {v.value for v in by_key["category"].values}
    agency_values = {v.value for v in by_key["agency"].values}

    assert category_values == {
        "solar_system",
        "stars_galaxies",
        "cosmology",
        "missions",
        "instruments",
        "space_science",
    }
    assert agency_values == {
        "nasa",
        "esa",
        "isro",
        "jaxa",
        "soviet_russian",
        "cnsa",
        "multi",
    }


def test_rejects_config_missing_required_field(tmp_path):
    raw = _raw_config(HISTORY_CONFIG)
    del raw["persona_prompt"]
    path = tmp_path / "missing-required.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")

    with pytest.raises(DomainConfigError) as excinfo:
        load_domain(path)
    assert "persona_prompt" in str(excinfo.value)


def test_rejects_config_with_wrong_facet_count(tmp_path):
    raw = _raw_config(HISTORY_CONFIG)
    raw["facets"] = raw["facets"][:1]
    path = tmp_path / "one-facet.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")

    with pytest.raises(DomainConfigError) as excinfo:
        load_domain(path)
    assert "exactly two" in str(excinfo.value)


def test_missing_file_raises_clear_error(tmp_path):
    with pytest.raises(DomainConfigError) as excinfo:
        load_domain(tmp_path / "does-not-exist.yaml")
    assert "not found" in str(excinfo.value).lower()


def test_domain_file_env_override(tmp_path, monkeypatch):
    raw = _raw_config(HISTORY_CONFIG)
    raw["app"]["name"] = "TestDomain"
    path = tmp_path / "domain.test.yaml"
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    monkeypatch.setenv("DOMAIN_FILE", str(path))
    get_domain.cache_clear()
    try:
        assert get_domain().app.name == "TestDomain"
    finally:
        get_domain.cache_clear()
