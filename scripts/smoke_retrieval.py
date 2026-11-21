#!/usr/bin/env python3
"""
RAG Engine - Retrieval Smoke Test
Runs a small set of queries through HybridRetriever + RerankerService using
whatever DOMAIN_FILE and DATA_DIR environment variables point at, and prints
the top 3 reranked results with their relevance gate decision.

A relative DATA_DIR from the environment is resolved against the repo root.
"""

import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent

# Resolve a relative DATA_DIR (from the environment) against the repo root
# before app.config builds its Settings object.
_raw_data_dir = os.environ.get("DATA_DIR")
if _raw_data_dir:
    _path = Path(_raw_data_dir)
    if not _path.is_absolute():
        os.environ["DATA_DIR"] = str(ROOT_DIR / _path)

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config import settings  # noqa: E402
from app.domain import get_domain  # noqa: E402
from app.rag.retrieve import HybridRetriever  # noqa: E402
from app.rag.rerank import RerankerService  # noqa: E402

QUERIES = [
    "What was Sputnik 1?",
    "Why did Voyager 1 leave the heliosphere?",
    "How did Chandrayaan-3 land near the lunar south pole?",
    "What is the Hubble tension?",
    "Is there an ocean on Europa?",
    "Who invented the iPhone?",
]
OFF_TOPIC_CONTROL_QUERY = QUERIES[-1]


def main() -> None:
    domain = get_domain()
    facet_fields = [facet.metadata_field for facet in domain.facets]

    print(f"[Smoke] Domain:        {domain.app.name}")
    print(f"[Smoke] DATA_DIR:      {settings.DATA_DIR}")
    print(f"[Smoke] Facet fields:  {', '.join(facet_fields)}")
    print(f"[Smoke] Threshold:     {settings.RELEVANCE_THRESHOLD}")

    retriever = HybridRetriever.get_instance()
    reranker = RerankerService.get_instance()

    failures = 0
    for query in QUERIES:
        print("\n" + "=" * 78)
        print(f"QUERY: {query}")
        print("=" * 78)

        candidates = retriever.retrieve(query=query, top_k=settings.TOP_K_RETRIEVAL)
        top_chunks, is_relevant, top_score = reranker.rerank(
            query,
            candidates,
            top_k=3,
            threshold=settings.RELEVANCE_THRESHOLD,
        )

        gate = "PASS" if is_relevant else "FAIL"
        print(
            f"Gate: {gate}  (top raw score {top_score:.4f} vs "
            f"threshold {settings.RELEVANCE_THRESHOLD})"
        )

        if not top_chunks:
            print("  (no candidates retrieved)")
        for rank, chunk in enumerate(top_chunks, start=1):
            raw = float(chunk.get("raw_rerank_score", 0.0))
            normalized = float(chunk.get("rerank_score", 0.0))
            facet_text = " | ".join(
                f"{field}={chunk.get(field)!r}" for field in facet_fields
            )
            row_gate = "PASS" if raw >= settings.RELEVANCE_THRESHOLD else "FAIL"
            print(
                f"  {rank}. {chunk.get('title', '<untitled>')} "
                f"| score={normalized:.4f} (raw={raw:.4f}) "
                f"| {facet_text} | gate={row_gate}"
            )

        if query == OFF_TOPIC_CONTROL_QUERY and is_relevant:
            failures += 1
            print(
                "[Warning] Off-topic control query was NOT gated out "
                f"(raw score {top_score:.4f} >= threshold {settings.RELEVANCE_THRESHOLD})."
            )

    print("\n" + "=" * 78)
    if failures:
        print(f"[Smoke] FAILED: {failures} off-topic control query passed the gate.")
        raise SystemExit(1)
    print("[Smoke] OK: the off-topic control query was gated out.")


if __name__ == "__main__":
    main()
