#!/usr/bin/env python3
"""
Orbitarium - Retrieval, Gate, Generation & Map Evaluation Suite.

Runs curated cases from eval/cases.yaml and reports:
- Retrieval ablation without an LLM: dense_only, bm25_only, hybrid_rrf and
  hybrid_rerank (production path, including the per-article cap).
- Relevance-gate behaviour at the configured threshold.
- Optional live generation checks (--gen) with citation/refusal/greeting rules.
- Cross-article category purity of the 3D UMAP map.

Outputs eval/results/<timestamp>.json and eval/results/latest.md.
"""

import argparse
import asyncio
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import yaml

# Inject system certificate store for Windows SSL reliability
try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.config import settings
from app.domain import get_domain
from app.rag.retrieve import HybridRetriever
from app.rag.rerank import RerankerService
from app.rag.generate import GenerationService
from app.rag.guard import designators_supported
from app.rag.prompts import OFF_TOPIC_REFUSAL_TEXT, UNGROUNDED_REFUSAL_TEXT

CASES_PATH = ROOT_DIR / "eval" / "cases.yaml"
MAP_PATH = settings.DATA_DIR / "map.json"

GROUP_ORDER = [
    "direct",
    "paraphrase",
    "non_us",
    "compound",
    "refusal_offtopic",
    "refusal_invented",
    "filtered",
]
ANSWER_GROUPS = ["direct", "paraphrase", "non_us", "compound", "filtered"]
REFUSAL_GROUPS = ["refusal_offtopic", "refusal_invented"]
CONFIGS = ["dense_only", "bm25_only", "hybrid_rrf", "hybrid_rerank"]

GREETING_RE = re.compile(
    r"^\s*(?:welcome|hello|hi|hey|greetings|"
    r"good\s+(?:morning|afternoon|evening)|i\s+am\s+orbitarium)\b",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------- #
# Case loading / retrieval helpers
# --------------------------------------------------------------------------- #
def load_cases(path: Path = CASES_PATH) -> List[Dict[str, Any]]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise SystemExit(f"FATAL: {path} must contain a YAML list of cases.")
    return raw


def _facet_to_metadata_field() -> Dict[str, str]:
    """Map domain facet keys (category/agency) to metadata field names."""
    return {facet.key: facet.metadata_field for facet in get_domain().facets}


def _retrieval_filters(
    case: Dict[str, Any], facet_map: Dict[str, str]
) -> Dict[str, str]:
    """Translate case filters (facet keys) into retrieval metadata fields."""
    filters = case.get("filters") or {}
    return {
        facet_map.get(str(key), str(key)): str(value)
        for key, value in filters.items()
    }


def _dedupe_titles(titles: Iterable[str]) -> List[str]:
    seen = set()
    ordered: List[str] = []
    for title in titles:
        if title not in seen:
            seen.add(title)
            ordered.append(title)
    return ordered


def _titles_from_indices(
    retriever: HybridRetriever,
    indices: Sequence[int],
    filters: Dict[str, str],
    year_min: Optional[int],
    year_max: Optional[int],
) -> List[str]:
    titles: List[str] = []
    for idx in indices:
        chunk = retriever.metadata[int(idx)]
        if not retriever._passes_filters(chunk, filters, year_min, year_max):
            continue
        titles.append(chunk.get("title", ""))
    return _dedupe_titles(titles)


def run_case(
    case: Dict[str, Any],
    retriever: HybridRetriever,
    reranker: RerankerService,
    facet_map: Dict[str, str],
) -> Dict[str, Any]:
    """Run all four retrieval configurations plus the production gate for a case."""
    question = case["question"]
    filters = _retrieval_filters(case, facet_map)
    year_min = case.get("year_min")
    year_max = case.get("year_max")
    expected = list(case.get("expected_titles") or [])

    dense_indices = retriever.search_dense(
        question, top_k=settings.DENSE_TOP_K
    )
    dense_titles = _titles_from_indices(
        retriever, dense_indices, filters, year_min, year_max
    )

    sparse_indices = retriever.search_sparse(
        question, top_k=settings.SPARSE_TOP_K
    )
    sparse_titles = _titles_from_indices(
        retriever, sparse_indices, filters, year_min, year_max
    )

    candidates = retriever.retrieve(
        query=question,
        filters=filters,
        top_k=settings.TOP_K_RETRIEVAL,
        year_min=year_min,
        year_max=year_max,
    )
    rrf_titles = _dedupe_titles(c.get("title", "") for c in candidates)

    # Production path: rerank + per-article cap. Request at least 5 so hit@5
    # can be measured even when TOP_K_RERANK is configured lower.
    top_chunks, is_relevant, top_score = reranker.rerank(
        query=question,
        candidates=candidates,
        top_k=max(settings.TOP_K_RERANK, 5),
        threshold=settings.RELEVANCE_THRESHOLD,
        max_chunks_per_article=settings.MAX_CHUNKS_PER_ARTICLE,
    )
    rerank_titles = _dedupe_titles(c.get("title", "") for c in top_chunks)

    # Production entity guard, evaluated on the same top-N chunks generation sees.
    entity_ok, missing_designators = designators_supported(question, top_chunks)

    return {
        "id": case["id"],
        "group": case["group"],
        "split": case["split"],
        "question": question,
        "expected_titles": expected,
        "expect": case["expect"],
        "filters": filters,
        "year_min": year_min,
        "year_max": year_max,
        "titles": {
            "dense_only": dense_titles,
            "bm25_only": sparse_titles,
            "hybrid_rrf": rrf_titles,
            "hybrid_rerank": rerank_titles,
        },
        "is_relevant": bool(is_relevant),
        "top_score": float(top_score),
        "entity_ok": bool(entity_ok),
        "missing_designators": missing_designators,
        "top_chunks": top_chunks,
    }


# --------------------------------------------------------------------------- #
# Retrieval metrics
# --------------------------------------------------------------------------- #
def _empty_bucket() -> Dict[str, Any]:
    return {
        "n": 0,
        "hit1": 0,
        "hit3": 0,
        "hit5": 0,
        "mrr_sum": 0.0,
        "compound_n": 0,
        "compound_all5": 0,
    }


def _update_bucket(
    bucket: Dict[str, Any],
    ranked_titles: Sequence[str],
    expected_titles: Sequence[str],
    is_compound: bool,
) -> None:
    bucket["n"] += 1
    expected = set(expected_titles)

    for k, key in ((1, "hit1"), (3, "hit3"), (5, "hit5")):
        if any(title in expected for title in ranked_titles[:k]):
            bucket[key] += 1

    reciprocal_rank = 0.0
    for rank, title in enumerate(ranked_titles, start=1):
        if title in expected:
            reciprocal_rank = 1.0 / rank
            break
    bucket["mrr_sum"] += reciprocal_rank

    if is_compound:
        bucket["compound_n"] += 1
        top5 = set(ranked_titles[:5])
        if all(title in top5 for title in expected):
            bucket["compound_all5"] += 1


def _bucket_rates(bucket: Dict[str, Any]) -> Dict[str, Any]:
    n = bucket["n"]
    if not n:
        return {
            "n": 0,
            "hit@1": None,
            "hit@3": None,
            "hit@5": None,
            "mrr": None,
            "all_parts_hit@5": None,
        }
    return {
        "n": n,
        "hit@1": bucket["hit1"] / n,
        "hit@3": bucket["hit3"] / n,
        "hit@5": bucket["hit5"] / n,
        "mrr": bucket["mrr_sum"] / n,
        "all_parts_hit@5": (
            bucket["compound_all5"] / bucket["compound_n"]
            if bucket["compound_n"]
            else None
        ),
    }


# --------------------------------------------------------------------------- #
# Generation evaluation
# --------------------------------------------------------------------------- #
def select_generation_cases(
    cases: Sequence[Dict[str, Any]], limit: int
) -> List[Dict[str, Any]]:
    """Round-robin across groups so refusals and answers both get sampled."""
    by_group: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for case in cases:
        by_group[case["group"]].append(case)

    selected: List[Dict[str, Any]] = []
    position = 0
    while len(selected) < limit:
        added = False
        for group in [g for g in GROUP_ORDER if g in by_group]:
            if position < len(by_group[group]):
                selected.append(by_group[group][position])
                added = True
                if len(selected) >= limit:
                    break
        if not added:
            break
        position += 1
    return selected


async def run_generation(
    gen_cases: Sequence[Dict[str, Any]],
    records_by_id: Dict[str, Dict[str, Any]],
    generator: GenerationService,
    delay: float,
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []

    for index, case in enumerate(gen_cases):
        record = records_by_id[case["id"]]
        answer_text = ""
        sources: List[Dict[str, Any]] = []
        status = "unknown"
        model = "unknown"

        async for event in generator.stream_chat(
            user_query=case["question"],
            context_chunks=record["top_chunks"],
            chat_history=[],
            is_grounded=record["is_relevant"],
            rewritten_query=None,
            filters=record["filters"],
            year_min=record["year_min"],
            year_max=record["year_max"],
        ):
            event_name = event.get("event")
            data = event.get("data", {})
            if event_name == "token":
                answer_text += data.get("text", "")
            elif event_name == "sources":
                sources = data or []
            elif event_name == "done":
                status = data.get("status", "unknown")
                model = data.get("model", "unknown")

        cited_numbers = sorted(
            {int(n) for n in re.findall(r"\[(\d+)\]", answer_text)}
        )
        source_ids = {source.get("id") for source in sources}
        valid_citations = bool(cited_numbers) and all(
            number in source_ids for number in cited_numbers
        )
        cited_titles = {
            source.get("title", "")
            for source in sources
            if source.get("id") in cited_numbers
        }
        expected = set(case.get("expected_titles") or [])
        cited_expected_title = bool(cited_titles & expected)
        refused = (
            status in {"refused_off_topic", "ungrounded_rejected"}
            or UNGROUNDED_REFUSAL_TEXT in answer_text
            or OFF_TOPIC_REFUSAL_TEXT in answer_text
        )
        opens_with_greeting = bool(GREETING_RE.match(answer_text))

        rows.append(
            {
                "id": case["id"],
                "group": case["group"],
                "expect": case["expect"],
                "question": case["question"],
                "status": status,
                "model": model,
                "answer": answer_text,
                "source_titles": [s.get("title", "") for s in sources],
                "cited_numbers": cited_numbers,
                "valid_citations": valid_citations,
                "cited_expected_title": cited_expected_title,
                "refused": refused,
                "opens_with_greeting": opens_with_greeting,
            }
        )

        if index < len(gen_cases) - 1:
            await asyncio.sleep(delay)

    return rows


# --------------------------------------------------------------------------- #
# Map metric
# --------------------------------------------------------------------------- #
def compute_map_metric(path: Path = MAP_PATH) -> Dict[str, Any]:
    if not path.exists():
        return {"mean": None, "n_points": 0, "error": f"{path} is missing"}

    payload = json.loads(path.read_text(encoding="utf-8"))
    coords = np.column_stack(
        [payload["x"], payload["y"], payload["z"]]
    ).astype(np.float64)
    title_idx = np.asarray(payload["title_idx"], dtype=np.int64)
    categories = np.asarray(payload["category"], dtype=object)

    n = len(coords)
    if n == 0:
        return {"mean": None, "n_points": 0, "error": "map has no points"}

    from sklearn.neighbors import NearestNeighbors

    k = min(n, 80)
    neighbors = NearestNeighbors(n_neighbors=k, metric="euclidean")
    neighbors.fit(coords)
    _, indices = neighbors.kneighbors(coords)

    shares: List[float] = []
    for i in range(n):
        different_article = [
            int(j)
            for j in indices[i]
            if j != i and title_idx[j] != title_idx[i]
        ][:10]
        if different_article:
            shares.append(
                float(np.mean(categories[different_article] == categories[i]))
            )

    return {
        "mean": float(np.mean(shares)) if shares else None,
        "n_points": len(shares),
        "k": 10,
    }


# --------------------------------------------------------------------------- #
# Markdown rendering
# --------------------------------------------------------------------------- #
def _fmt(value: Optional[float], digits: int = 3) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def _ratio(numerator: int, denominator: int) -> Optional[float]:
    return numerator / denominator if denominator else None


def _escape(text: Any) -> str:
    return str(text).replace("|", "\\|")


def _retrieval_row(
    config: str, group: str, bucket: Dict[str, Any]
) -> str:
    return (
        f"| {config} | {group} | {bucket['n']} | "
        f"{_fmt(bucket['hit@1'])} | {_fmt(bucket['hit@3'])} | "
        f"{_fmt(bucket['hit@5'])} | {_fmt(bucket['mrr'])} | "
        f"{_fmt(bucket['all_parts_hit@5'])} |"
    )


def render_markdown(
    *,
    split: str,
    n_cases: int,
    timestamp: str,
    retrieval: Dict[str, Dict[str, Any]],
    misses: Sequence[Dict[str, Any]],
    gate: Dict[str, Any],
    generation: Optional[Dict[str, Any]],
    generation_cases: Sequence[Dict[str, Any]],
    map_metric: Dict[str, Any],
) -> str:
    lines: List[str] = [
        f"# Orbitarium Evaluation — {split}",
        "",
        f"_Generated {timestamp} UTC • {n_cases} cases • "
        f"threshold {settings.RELEVANCE_THRESHOLD}_",
        "",
        "## Retrieval ablation (answer cases)",
        "",
        "| Config | Group | N | hit@1 | hit@3 | hit@5 | MRR | all-parts hit@5 |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]

    for config in CONFIGS:
        lines.append(
            _retrieval_row(config, "overall", retrieval[config]["overall"])
        )
        for group in ANSWER_GROUPS:
            bucket = retrieval[config]["by_group"].get(group)
            if bucket:
                lines.append(_retrieval_row(config, group, bucket))

    lines.extend(
        [
            "",
            "## Gate evaluation",
            "",
            f"Threshold: `{gate['threshold']}` • "
            f"entity check: `{'on' if gate.get('entity_check_enabled') else 'off'}`",
            "",
            "| Metric | Value | Count |",
            "|---|---:|---:|",
            (
                "| refusal_invented recall (gate only) | "
                f"{_fmt(_ratio(gate['refusal_invented']['refused'], gate['refusal_invented']['n']))} | "
                f"{gate['refusal_invented']['refused']}/{gate['refusal_invented']['n']} |"
            ),
            (
                "| refusal_invented recall (+ entity check) | "
                f"{_fmt(_ratio(gate['refusal_invented']['refused_entity'], gate['refusal_invented']['n']))} | "
                f"{gate['refusal_invented']['refused_entity']}/{gate['refusal_invented']['n']} |"
            ),
            (
                "| refusal_offtopic recall (gate only) | "
                f"{_fmt(_ratio(gate['refusal_offtopic']['refused'], gate['refusal_offtopic']['n']))} | "
                f"{gate['refusal_offtopic']['refused']}/{gate['refusal_offtopic']['n']} |"
            ),
            (
                "| refusal_offtopic recall (+ entity check) | "
                f"{_fmt(_ratio(gate['refusal_offtopic']['refused_entity'], gate['refusal_offtopic']['n']))} | "
                f"{gate['refusal_offtopic']['refused_entity']}/{gate['refusal_offtopic']['n']} |"
            ),
            (
                "| answer false-refusal rate (gate only) | "
                f"{_fmt(_ratio(gate['answer']['false_refusals'], gate['answer']['n']))} | "
                f"{gate['answer']['false_refusals']}/{gate['answer']['n']} |"
            ),
            (
                "| answer false-refusal rate (+ entity check) | "
                f"{_fmt(_ratio(gate['answer']['false_refusals_entity'], gate['answer']['n']))} | "
                f"{gate['answer']['false_refusals_entity']}/{gate['answer']['n']} |"
            ),
            "",
            "### Best raw score per refusal case",
            "",
            "| ID | Group | Best raw score | Gate | Missing designators | With entity check | Question |",
            "|---|---|---:|---|---|---|---|",
        ]
    )
    for row in gate["refusal_scores"]:
        missing = ", ".join(row.get("missing_designators") or []) or "—"
        lines.append(
            f"| {row['id']} | {row['group']} | {row['best_raw_score']:.4f} | "
            f"{row['gate']} | {_escape(missing)} | {row['with_entity_check']} | "
            f"{_escape(row['question'])} |"
        )

    lines.extend(["", "### hybrid_rerank hit@5 misses", ""])
    if misses:
        lines.extend(
            [
                "| ID | Group | Expected titles | hybrid_rerank top 5 |",
                "|---|---|---|---|",
            ]
        )
        for miss in misses:
            lines.append(
                f"| {miss['id']} | {miss['group']} | "
                f"{_escape(', '.join(miss['expected_titles']))} | "
                f"{_escape(', '.join(miss['top5']) or '—')} |"
            )
    else:
        lines.append("None.")

    lines.extend(["", "## Generation evaluation", ""])
    if generation is None:
        lines.append("Skipped (pass `--gen` to run live generation checks).")
    else:
        lines.extend(
            [
                "| Metric | Rate | Count |",
                "|---|---:|---:|",
                (
                    "| answer citation validity | "
                    f"{_fmt(_ratio(generation['citation_valid'], generation['answer_n']))} | "
                    f"{generation['citation_valid']}/{generation['answer_n']} |"
                ),
                (
                    "| answer cited expected title | "
                    f"{_fmt(_ratio(generation['cited_expected_title'], generation['answer_n']))} | "
                    f"{generation['cited_expected_title']}/{generation['answer_n']} |"
                ),
                (
                    "| refusal cases refused | "
                    f"{_fmt(_ratio(generation['refused'], generation['refusal_n']))} | "
                    f"{generation['refused']}/{generation['refusal_n']} |"
                ),
                (
                    "| no greeting opener | "
                    f"{_fmt(_ratio(generation['no_greeting'], generation['n']))} | "
                    f"{generation['no_greeting']}/{generation['n']} |"
                ),
                "",
                "| ID | Group | Status | Valid citations | Cited expected title | Refused | No greeting |",
                "|---|---|---|---:|---:|---:|---:|",
            ]
        )
        for row in generation_cases:
            lines.append(
                f"| {row['id']} | {row['group']} | {row['status']} | "
                f"{'yes' if row['valid_citations'] else 'no'} | "
                f"{'yes' if row['cited_expected_title'] else 'no'} | "
                f"{'yes' if row['refused'] else 'no'} | "
                f"{'yes' if not row['opens_with_greeting'] else 'no'} |"
            )

    lines.extend(["", "## Map metric", ""])
    if map_metric.get("mean") is None:
        lines.append(
            f"Unavailable: {map_metric.get('error', 'no usable points')}"
        )
    else:
        lines.append(
            "Cross-article category purity (10 nearest neighbors from a "
            f"different article): **{map_metric['mean']:.4f}** "
            f"(n={map_metric['n_points']} points)"
        )

    lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main() -> int:
    parser = argparse.ArgumentParser(
        description="Orbitarium retrieval / gate / generation evaluation."
    )
    parser.add_argument(
        "--split",
        choices=["dev", "holdout", "all"],
        default="dev",
        help="Case split to evaluate (default: dev)",
    )
    parser.add_argument(
        "--gen",
        action="store_true",
        help="Enable live generation evaluation (uses Gemini quota)",
    )
    parser.add_argument(
        "--gen-limit",
        type=int,
        default=15,
        help="Maximum number of generation cases (default: 15)",
    )
    parser.add_argument(
        "--gen-delay",
        type=float,
        default=7.0,
        help="Seconds to wait between generation calls (default: 7)",
    )
    parser.add_argument(
        "--out-dir",
        default="eval/results",
        help="Output directory for JSON/Markdown (default: eval/results)",
    )
    args = parser.parse_args()

    all_cases = load_cases()
    if args.split == "all":
        selected = list(all_cases)
    else:
        selected = [case for case in all_cases if case["split"] == args.split]
    if not selected:
        raise SystemExit(f"FATAL: no cases found for split {args.split!r}.")

    retriever = HybridRetriever.get_instance()
    reranker = RerankerService.get_instance()
    facet_map = _facet_to_metadata_field()

    print(
        f"[Eval] Running {len(selected)} cases from split '{args.split}' "
        f"(threshold={settings.RELEVANCE_THRESHOLD})..."
    )
    records: List[Dict[str, Any]] = []
    for index, case in enumerate(selected, start=1):
        records.append(run_case(case, retriever, reranker, facet_map))
        if index % 10 == 0 or index == len(selected):
            print(f"[Eval]   {index}/{len(selected)} cases")

    # Retrieval ablation aggregation
    buckets = {
        config: {
            "overall": _empty_bucket(),
            "by_group": {group: _empty_bucket() for group in ANSWER_GROUPS},
        }
        for config in CONFIGS
    }
    for record in records:
        if record["expect"] != "answer" or not record["expected_titles"]:
            continue
        is_compound = record["group"] == "compound"
        for config in CONFIGS:
            _update_bucket(
                buckets[config]["overall"],
                record["titles"][config],
                record["expected_titles"],
                is_compound,
            )
            group_bucket = buckets[config]["by_group"].get(record["group"])
            if group_bucket is not None:
                _update_bucket(
                    group_bucket,
                    record["titles"][config],
                    record["expected_titles"],
                    is_compound,
                )

    retrieval = {
        config: {
            "overall": _bucket_rates(config_buckets["overall"]),
            "by_group": {
                group: _bucket_rates(group_bucket)
                for group, group_bucket in config_buckets["by_group"].items()
                if group_bucket["n"]
            },
        }
        for config, config_buckets in buckets.items()
    }

    misses = []
    for record in records:
        if record["expect"] != "answer" or not record["expected_titles"]:
            continue
        top5 = record["titles"]["hybrid_rerank"][:5]
        if not any(title in set(top5) for title in record["expected_titles"]):
            misses.append(
                {
                    "id": record["id"],
                    "group": record["group"],
                    "question": record["question"],
                    "expected_titles": record["expected_titles"],
                    "top5": top5,
                }
            )

    # Gate evaluation (raw relevance gate, then the same gate plus entity check)
    gate: Dict[str, Any] = {
        "threshold": settings.RELEVANCE_THRESHOLD,
        "entity_check_enabled": settings.ENTITY_CHECK_ENABLED,
        "refusal_invented": {"n": 0, "refused": 0, "refused_entity": 0},
        "refusal_offtopic": {"n": 0, "refused": 0, "refused_entity": 0},
        "answer": {"n": 0, "false_refusals": 0, "false_refusals_entity": 0},
        "refusal_scores": [],
    }
    for record in records:
        gate_refuse = not record["is_relevant"]
        entity_refuse = not record.get("entity_ok", True)
        combined_refuse = gate_refuse or entity_refuse
        with_entity = "refuse" if combined_refuse else "pass"

        if record["expect"] == "refuse":
            if record["group"] in REFUSAL_GROUPS:
                gate[record["group"]]["n"] += 1
                if gate_refuse:
                    gate[record["group"]]["refused"] += 1
                if combined_refuse:
                    gate[record["group"]]["refused_entity"] += 1
            gate["refusal_scores"].append(
                {
                    "id": record["id"],
                    "group": record["group"],
                    "question": record["question"],
                    "best_raw_score": round(record["top_score"], 4),
                    "gate": "refuse" if gate_refuse else "pass",
                    "missing_designators": record.get("missing_designators", []),
                    "with_entity_check": with_entity,
                }
            )
        else:
            gate["answer"]["n"] += 1
            if gate_refuse:
                gate["answer"]["false_refusals"] += 1
            if combined_refuse:
                gate["answer"]["false_refusals_entity"] += 1

    # Optional generation evaluation
    generation_summary: Optional[Dict[str, Any]] = None
    generation_records: List[Dict[str, Any]] = []
    if args.gen:
        gen_cases = select_generation_cases(selected, args.gen_limit)
        print(
            f"[Eval] Generation eval on {len(gen_cases)} cases "
            f"(delay={args.gen_delay}s)..."
        )
        generator = GenerationService()
        records_by_id = {record["id"]: record for record in records}
        generation_records = asyncio.run(
            run_generation(
                gen_cases,
                records_by_id,
                generator,
                args.gen_delay,
            )
        )
        answer_rows = [
            row for row in generation_records if row["expect"] == "answer"
        ]
        refusal_rows = [
            row for row in generation_records if row["expect"] == "refuse"
        ]
        generation_summary = {
            "n": len(generation_records),
            "answer_n": len(answer_rows),
            "citation_valid": sum(
                1 for row in answer_rows if row["valid_citations"]
            ),
            "cited_expected_title": sum(
                1 for row in answer_rows if row["cited_expected_title"]
            ),
            "refusal_n": len(refusal_rows),
            "refused": sum(1 for row in refusal_rows if row["refused"]),
            "no_greeting": sum(
                1 for row in generation_records if not row["opens_with_greeting"]
            ),
        }

    map_metric = compute_map_metric()

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = ROOT_DIR / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.now(timezone.utc)
    timestamp = now.strftime("%Y-%m-%d %H:%M:%S")
    stamp = now.strftime("%Y%m%dT%H%M%S%fZ")

    markdown = render_markdown(
        split=args.split,
        n_cases=len(selected),
        timestamp=timestamp,
        retrieval=retrieval,
        misses=misses,
        gate=gate,
        generation=generation_summary,
        generation_cases=generation_records,
        map_metric=map_metric,
    )

    public_cases = [
        {key: value for key, value in record.items() if key != "top_chunks"}
        for record in records
    ]
    payload = {
        "timestamp": now.isoformat(),
        "split": args.split,
        "n_cases": len(selected),
        "threshold": settings.RELEVANCE_THRESHOLD,
        "config": {
            "dense_top_k": settings.DENSE_TOP_K,
            "sparse_top_k": settings.SPARSE_TOP_K,
            "top_k_retrieval": settings.TOP_K_RETRIEVAL,
            "top_k_rerank": settings.TOP_K_RERANK,
            "max_chunks_per_article": settings.MAX_CHUNKS_PER_ARTICLE,
            "year_field": settings.YEAR_FIELD,
            "entity_check_enabled": settings.ENTITY_CHECK_ENABLED,
        },
        "retrieval": retrieval,
        "retrieval_misses": misses,
        "gate": gate,
        "generation": generation_summary,
        "generation_cases": generation_records,
        "map": map_metric,
        "cases": public_cases,
    }

    json_path = out_dir / f"{stamp}.json"
    md_path = out_dir / "latest.md"
    json_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    md_path.write_text(markdown, encoding="utf-8")

    print()
    print(markdown)
    print()
    print(f"[Eval] JSON: {json_path}")
    print(f"[Eval] Markdown: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
