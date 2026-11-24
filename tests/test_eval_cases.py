"""
Structural validation for the Orbitarium evaluation case set (eval/cases.yaml).

These tests keep the benchmark honest: every expected title must exist in the
indexed corpus, group sizes are fixed, the holdout split is exactly 20 cases,
and refusal cases never carry expected titles.
"""

import json
from collections import Counter
from pathlib import Path

import pytest
import yaml

ROOT_DIR = Path(__file__).resolve().parent.parent
CASES_PATH = ROOT_DIR / "eval" / "cases.yaml"
METADATA_PATH = ROOT_DIR / "data" / "orbitarium" / "metadata.json"

EXPECTED_GROUP_COUNTS = {
    "direct": 15,
    "paraphrase": 12,
    "non_us": 10,
    "compound": 6,
    "refusal_offtopic": 5,
    "refusal_invented": 6,
    "filtered": 6,
}
EXPECTED_HOLDOUT = 20
REFUSAL_GROUPS = {"refusal_offtopic", "refusal_invented"}


@pytest.fixture(scope="module")
def cases():
    assert CASES_PATH.exists(), f"{CASES_PATH} is missing"
    payload = yaml.safe_load(CASES_PATH.read_text(encoding="utf-8"))
    assert isinstance(payload, list), "eval/cases.yaml must be a list of cases"
    return payload


@pytest.fixture(scope="module")
def corpus_titles():
    metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    return {chunk["title"] for chunk in metadata}


def test_cases_load_and_have_required_fields(cases):
    required = {"id", "question", "group", "split", "expected_titles", "expect"}
    assert cases, "no cases found"

    for case in cases:
        missing = required - set(case)
        assert not missing, f"{case.get('id')} missing fields: {sorted(missing)}"
        assert case["question"].strip(), f"{case['id']} has an empty question"
        assert isinstance(case["expected_titles"], list), case["id"]
        assert case["split"] in {"dev", "holdout"}, case["id"]
        assert case["expect"] in {"answer", "refuse"}, case["id"]
        assert case["group"] in EXPECTED_GROUP_COUNTS, case["id"]


def test_case_ids_are_unique(cases):
    ids = [case["id"] for case in cases]
    duplicates = [case_id for case_id, n in Counter(ids).items() if n > 1]
    assert not duplicates, f"duplicate case ids: {duplicates}"


def test_expected_titles_exist_in_metadata(cases, corpus_titles):
    missing = [
        (case["id"], title)
        for case in cases
        for title in case["expected_titles"]
        if title not in corpus_titles
    ]
    assert not missing, f"expected titles missing from metadata: {missing}"


def test_group_counts_match_spec(cases):
    actual = Counter(case["group"] for case in cases)
    assert dict(actual) == EXPECTED_GROUP_COUNTS


def test_exactly_twenty_holdout_cases(cases):
    holdout = [case for case in cases if case["split"] == "holdout"]
    assert len(holdout) == EXPECTED_HOLDOUT

    # Holdout should still exercise every group, not just the easy ones.
    assert set(case["group"] for case in holdout) == set(EXPECTED_GROUP_COUNTS)


def test_refusal_cases_have_no_expected_titles(cases):
    offenders = [
        case["id"]
        for case in cases
        if case["group"] in REFUSAL_GROUPS and case["expected_titles"]
    ]
    assert not offenders, f"refusal cases must not expect titles: {offenders}"


def test_answer_cases_expect_titles(cases):
    offenders = [
        case["id"]
        for case in cases
        if case["expect"] == "answer" and not case["expected_titles"]
    ]
    assert not offenders, f"answer cases need expected titles: {offenders}"
