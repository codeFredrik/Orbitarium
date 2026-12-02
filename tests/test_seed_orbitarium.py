"""
Validation tests for config/seed_topics.orbitarium.yaml (offline, no network):
- at least 280 entries
- no duplicate titles
- every category/agency value exists in the domain.orbitarium.yaml facets
- year is an integer or null
"""

from collections import Counter

import pytest
import yaml

from app.config import settings
from app.domain import load_domain

SEED_PATH = settings.CONFIG_DIR / "seed_topics.orbitarium.yaml"
DOMAIN_PATH = settings.CONFIG_DIR / "domain.orbitarium.yaml"


@pytest.fixture(scope="module")
def seed_topics():
    return yaml.safe_load(SEED_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def domain():
    return load_domain(DOMAIN_PATH)


def test_minimum_entry_count(seed_topics):
    assert len(seed_topics) >= 280


def test_no_duplicate_titles(seed_topics):
    titles = [topic["title"] for topic in seed_topics]
    duplicates = {title for title, count in Counter(titles).items() if count > 1}
    assert not duplicates, f"duplicate titles: {sorted(duplicates)}"


def test_categories_and_agencies_exist_in_domain_facets(seed_topics, domain):
    facet_values = {facet.key: {value.value for value in facet.values} for facet in domain.facets}

    for topic in seed_topics:
        assert topic.get("title"), f"entry missing title: {topic}"
        assert topic.get("wiki_page"), f"entry missing wiki_page: {topic.get('title')}"
        assert topic["category"] in facet_values["category"], (
            f"{topic['title']}: unknown category {topic['category']!r}"
        )
        assert topic["agency"] in facet_values["agency"], (
            f"{topic['title']}: unknown agency {topic['agency']!r}"
        )


def test_year_is_integer_or_null(seed_topics):
    for topic in seed_topics:
        assert "year" in topic, f"{topic['title']}: missing year field"
        year = topic["year"]
        assert year is None or (isinstance(year, int) and not isinstance(year, bool)), (
            f"{topic['title']}: year must be int or null, got {year!r}"
        )


def test_include_sections_is_optional_list_of_strings(seed_topics):
    """Optional include_sections must be a non-empty list of non-blank strings."""
    for topic in seed_topics:
        if "include_sections" not in topic:
            continue

        sections = topic["include_sections"]
        assert isinstance(sections, list), (
            f"{topic['title']}: include_sections must be a list, "
            f"got {type(sections).__name__}"
        )
        assert sections, f"{topic['title']}: include_sections must not be empty"

        for section in sections:
            assert isinstance(section, str), (
                f"{topic['title']}: include_sections entries must be strings"
            )
            assert section.strip(), f"{topic['title']}: include_sections entry is blank"


def test_print_category_and_agency_counts(seed_topics):
    category_counts = Counter(topic["category"] for topic in seed_topics)
    agency_counts = Counter(topic["agency"] for topic in seed_topics)

    print(f"\nTotal entries: {len(seed_topics)}")
    print("Entries per category:")
    for category, count in sorted(category_counts.items()):
        print(f"  {category}: {count}")
    print("Entries per agency:")
    for agency, count in sorted(agency_counts.items()):
        print(f"  {agency}: {count}")

    assert sum(category_counts.values()) == len(seed_topics)
    assert sum(agency_counts.values()) == len(seed_topics)
