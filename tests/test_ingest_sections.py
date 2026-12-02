"""
Offline tests for per-entry section selection and duplicate removal in
scripts/ingest.py (no network, no index writes):

- include_sections restricts chunks to the listed headings (any level), is
  exempt from the --max-chunks cap, and anchors each URL to its section
- a missing listed section skips the entry with "section_not_found: <title>"
- dedupe_chunks keeps the first occurrence in seed order and records the drops
- entries without include_sections keep the original all-sections behaviour
"""

import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import scripts.ingest as ingest  # noqa: E402

# 40 words per block: over the 35-word minimum, under the 320-word target, so
# each section becomes exactly one chunk.
WORDS = " ".join(["word"] * 40)


def _section(marker: str) -> str:
    return f"{marker} {WORDS}"


PAGE = {
    "title": "Hubble's law",
    "fullurl": "https://en.wikipedia.org/wiki/Hubble%27s_law",
    "extract": "\n".join(
        [
            "Overview " + WORDS,
            "== Discovery ==",
            _section("discovery-marker"),
            "== Determining the Hubble constant ==",
            _section("determining-marker"),
            "=== Precision cosmology and the Hubble tension ===",
            _section("precision-marker"),
            "== Reducing systematic errors ==",
            _section("systematics-marker"),
            "==== Possible resolutions of the Hubble tension ====",
            _section("resolutions-marker"),
            "== See also ==",
            _section("see-also-marker"),
        ]
    ),
    "image_url": "https://example.invalid/image.png",
}

INCLUDED = [
    "Determining the Hubble constant",
    "Precision cosmology and the Hubble tension",
    "Reducing systematic errors",
    "Possible resolutions of the Hubble tension",
]


def _topic(**overrides):
    topic = {
        "title": "Hubble tension",
        "wiki_page": "Hubble's_law",
        "category": "cosmology",
        "agency": "multi",
        "year": 2019,
    }
    topic.update(overrides)
    return topic


@pytest.fixture
def cached_page(monkeypatch):
    monkeypatch.setattr(
        ingest, "fetch_wikipedia_extract", lambda *args, **kwargs: dict(PAGE)
    )


def test_include_sections_selects_only_listed_headings(cached_page):
    chunks, skip_reason, available = ingest.process_topic(
        _topic(include_sections=INCLUDED), max_chunks_per_topic=2
    )

    assert skip_reason is None
    assert available == len(chunks) == 4

    assert [chunk["section"] for chunk in chunks] == INCLUDED
    for chunk in chunks:
        assert chunk["title"] == "Hubble tension"
        assert chunk["category"] == "cosmology"
        assert chunk["agency"] == "multi"
        assert chunk["year"] == 2019
        assert chunk["url"] == (
            PAGE["fullurl"] + "#" + chunk["section"].replace(" ", "_")
        )

    text = " ".join(chunk["text"] for chunk in chunks)
    for marker in ("determining", "precision", "systematics", "resolutions"):
        assert f"{marker}-marker" in text
    for excluded in ("discovery-marker", "see-also-marker"):
        assert excluded not in text


def test_include_sections_is_exempt_from_the_max_chunks_cap(cached_page):
    chunks, skip_reason, available = ingest.process_topic(
        _topic(include_sections=INCLUDED), max_chunks_per_topic=1
    )

    assert skip_reason is None
    assert len(chunks) == 4
    assert available == 4


def test_missing_include_section_skips_the_entry_without_raising(cached_page):
    chunks, skip_reason, available = ingest.process_topic(
        _topic(include_sections=["Determining the Hubble constant", "No such section"])
    )

    assert chunks == []
    assert skip_reason == "section_not_found: No such section"
    assert available == 0


def test_fetch_error_still_returns_a_skip_reason(monkeypatch):
    monkeypatch.setattr(
        ingest, "fetch_wikipedia_extract", lambda *args, **kwargs: {"error": "missing"}
    )

    chunks, skip_reason, available = ingest.process_topic(_topic())

    assert chunks == []
    assert skip_reason == "missing"
    assert available == 0


def test_entries_without_include_sections_keep_all_sections(cached_page):
    chunks, skip_reason, available = ingest.process_topic(
        _topic(), max_chunks_per_topic=2
    )

    assert skip_reason is None
    assert len(chunks) == 2  # capped
    assert available == 6  # every non-discarded section could contribute a chunk

    sections = [chunk["section"] for chunk in chunks]
    assert sections == ["Overview", "Discovery"]
    for chunk in chunks:
        assert chunk["url"] == PAGE["fullurl"]  # no section anchor


def test_dedupe_keeps_first_occurrence_and_records_drops():
    chunks = [
        {"title": "Hubble's law", "section": "Overview", "text": "Alpha beta\n gamma."},
        {"title": "Cosmic web", "section": "Overview", "text": "Unique passage."},
        {"title": "Hubble tension", "section": "Interpretation", "text": "Alpha  beta gamma."},
    ]

    kept, dropped = ingest.dedupe_chunks(chunks)

    assert [chunk["title"] for chunk in kept] == ["Hubble's law", "Cosmic web"]
    assert dropped == [
        {
            "title": "Hubble tension",
            "section": "Interpretation",
            "kept_title": "Hubble's law",
        }
    ]


def test_dedupe_keeps_repeated_text_within_the_same_title():
    chunks = [
        {"title": "Apollo 11", "section": "Overview", "text": "Identical text."},
        {"title": "Apollo 11", "section": "Background", "text": "Identical text."},
    ]

    kept, dropped = ingest.dedupe_chunks(chunks)

    assert len(kept) == 1
    assert dropped[0]["kept_title"] == "Apollo 11"
