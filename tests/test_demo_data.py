"""
Tests for the pre-recorded demo transcripts in ``frontend/public/demo/``.

The recordings are produced by ``scripts/record_demo.py`` (which makes live
Gemini calls), so this module skips cleanly until that script has been run.
Validation rules come from ``scripts.demo_validation`` - the same module the
recorder uses - so the script and these tests can never disagree.
"""

import json
from pathlib import Path

import pytest

from scripts.demo_validation import RECORDING_KEYS, validate_recording

ROOT_DIR = Path(__file__).resolve().parents[1]
PUBLIC_DIR = ROOT_DIR / "frontend" / "public"
DEMO_DIR = PUBLIC_DIR / "demo"
INDEX_PATH = DEMO_DIR / "index.json"
MAP_PATH = PUBLIC_DIR / "data" / "map.json"
TOPICS_PATH = PUBLIC_DIR / "data" / "topics.json"

pytestmark = pytest.mark.skipif(
    not INDEX_PATH.is_file(),
    reason=(
        "frontend/public/demo/index.json is missing; run "
        "`python scripts/record_demo.py` to record the demo transcripts"
    ),
)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def index_payload():
    return load_json(INDEX_PATH)


@pytest.fixture(scope="module")
def recordings(index_payload):
    entries = []
    for entry in index_payload["questions"]:
        path = DEMO_DIR / f"{entry['id']}.json"
        entries.append((entry, load_json(path)))
    return entries


def test_index_is_valid_and_ids_are_unique(index_payload):
    assert index_payload["version"] == 1
    assert isinstance(index_payload["generated_at"], str)
    assert index_payload["generated_at"]
    assert isinstance(index_payload["model"], str)
    assert index_payload["model"]

    questions = index_payload["questions"]
    assert questions

    ids = [entry["id"] for entry in questions]
    assert len(ids) == len(set(ids)), "duplicate recording ids in index.json"

    for entry in questions:
        for key in ("id", "question", "kind", "category", "agency"):
            assert key in entry, f"index entry {entry.get('id')} is missing {key}"

        recording_path = DEMO_DIR / f"{entry['id']}.json"
        assert recording_path.is_file(), (
            f"{recording_path.relative_to(ROOT_DIR)} is listed in index.json but missing"
        )


def test_recordings_match_their_index_entries(recordings):
    for entry, recording in recordings:
        assert recording["id"] == entry["id"]
        assert recording["question"] == entry["question"]
        assert recording["kind"] == entry["kind"]


def test_recordings_have_the_required_keys(recordings):
    for entry, recording in recordings:
        missing = [key for key in RECORDING_KEYS if key not in recording]
        assert not missing, f"{entry['id']} is missing keys {missing}"

        assert isinstance(recording["answer"], str)
        assert isinstance(recording["sources"], list)
        assert isinstance(recording["events"], list) and recording["events"]

        for event in recording["events"]:
            assert set(event) == {"event", "data"}, entry["id"]
            assert isinstance(event["event"], str)
            assert isinstance(event["data"], (dict, list))


def test_recordings_pass_shared_validation(recordings):
    for entry, recording in recordings:
        problems = validate_recording(recording)
        assert problems == [], f"{entry['id']} failed validation: {problems}"


def test_sources_align_with_the_star_map(recordings):
    map_payload = load_json(MAP_PATH)
    total = map_payload["n"]
    titles = map_payload["titles"]
    title_idx = map_payload["title_idx"]

    for entry, recording in recordings:
        for source in recording["sources"]:
            chunk_id = source["chunk_id"]
            assert isinstance(chunk_id, int), entry["id"]
            assert 0 <= chunk_id < total, (
                f"{entry['id']}: chunk_id {chunk_id} outside 0..{total - 1}"
            )
            mapped_title = titles[title_idx[chunk_id]]
            assert mapped_title == source["title"], (
                f"{entry['id']}: chunk {chunk_id} maps to {mapped_title!r} "
                f"but the source says {source['title']!r}"
            )


def test_topics_snapshot_has_facets_and_year_range():
    topics = load_json(TOPICS_PATH)

    facets = topics["facets"]
    assert facets
    for facet in facets:
        assert facet["values"], f"facet {facet.get('key')} has no values"
        for value in facet["values"]:
            assert isinstance(value["count"], int)
            assert value["count"] >= 0

    year_range = topics["year_range"]
    assert isinstance(year_range, list) and len(year_range) == 2
    assert all(year is None or isinstance(year, int) for year in year_range)
