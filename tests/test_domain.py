"""
Tests for the domain configuration loader (app/domain.py):
- loads the bundled history config
- rejects a config missing a required field
- enforces exactly two facets
- honors the DOMAIN_FILE environment variable
"""

import yaml
import pytest

from app.config import settings
from app.domain import (
    DomainConfigError,
    get_domain,
    load_domain,
    resolve_domain_path,
)

HISTORY_CONFIG = settings.CONFIG_DIR / "domain.history.yaml"


def _raw_history_config() -> dict:
    return yaml.safe_load(HISTORY_CONFIG.read_text(encoding="utf-8"))


def test_loads_history_config():
    domain = load_domain(HISTORY_CONFIG)
    assert domain.app.name == "Chronicle"
    assert domain.persona_prompt.startswith("You are Chronicle")
    assert domain.refusal_service_down == "The archives are resting, return shortly."
    assert len(domain.off_topic_keywords) == 17
    assert len(domain.starter_questions) >= 5
    # Default resolution points at the bundled history domain.
    assert resolve_domain_path() == HISTORY_CONFIG


def test_facets_have_exactly_two_entries():
    domain = load_domain(HISTORY_CONFIG)
    assert len(domain.facets) == 2
    assert [facet.metadata_field for facet in domain.facets] == ["era", "region"]


def test_rejects_config_missing_required_field(tmp_path):
    raw = _raw_history_config()
    del raw["persona_prompt"]
    path = tmp_path / "missing-required.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")

    with pytest.raises(DomainConfigError) as excinfo:
        load_domain(path)
    assert "persona_prompt" in str(excinfo.value)


def test_rejects_config_with_wrong_facet_count(tmp_path):
    raw = _raw_history_config()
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
    raw = _raw_history_config()
    raw["app"]["name"] = "TestDomain"
    path = tmp_path / "domain.test.yaml"
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")

    monkeypatch.setenv("DOMAIN_FILE", str(path))
    get_domain.cache_clear()
    try:
        assert get_domain().app.name == "TestDomain"
    finally:
        get_domain.cache_clear()
