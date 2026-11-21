#!/usr/bin/env python3
"""
RAG Engine - Seed Embedding Cache
Reads an existing <out-dir>/metadata.json + index.faiss, reconstructs the
stored vectors, and populates <out-dir>/cache/embeddings.npz keyed by
sha1 of each chunk's exact passage text (the same key ingest.py uses).

This lets a rerun of scripts/ingest.py skip re-embedding unchanged chunks.
"""

import sys
import json
import hashlib
import argparse
from pathlib import Path
from typing import Any, Dict, List

import faiss
import numpy as np

# Make the project root importable when running `python scripts/seed_embedding_cache.py`.
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config import settings  # noqa: E402

EMBEDDING_CACHE_SUBPATH = Path("cache") / "embeddings.npz"


def build_passage_text(chunk: Dict[str, Any]) -> str:
    """The exact string embedded for a chunk (must match scripts/ingest.py)."""
    return f"Title: {chunk['title']} | Section: {chunk['section']}\n{chunk['text']}"


def sha1_text(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def resolve_out_dir(raw: str) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else ROOT_DIR / path


def fail(message: str) -> None:
    print(f"[Error] {message}", file=sys.stderr)
    raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Populate the embedding cache from an existing metadata.json + index.faiss"
    )
    parser.add_argument(
        "--out-dir",
        default=str(settings.DATA_DIR),
        help="Directory containing metadata.json and index.faiss (default: settings.DATA_DIR)",
    )
    args = parser.parse_args()

    out_dir = resolve_out_dir(args.out_dir)
    metadata_path = out_dir / "metadata.json"
    index_path = out_dir / "index.faiss"
    cache_path = out_dir / EMBEDDING_CACHE_SUBPATH

    for required in (metadata_path, index_path):
        if not required.exists():
            fail(f"Missing required artifact: {required}")

    try:
        metadata: List[Dict[str, Any]] = json.loads(metadata_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        fail(f"Could not parse {metadata_path}: {e}")

    try:
        index = faiss.read_index(str(index_path))
    except Exception as e:
        fail(f"Could not read FAISS index {index_path}: {e}")

    if len(metadata) != index.ntotal:
        fail(
            "Count mismatch between metadata and FAISS index: "
            f"metadata has {len(metadata)} chunks, index has {index.ntotal} vectors. "
            "Refusing to seed a partial/mismatched embedding cache."
        )

    if index.ntotal == 0:
        fail(f"FAISS index {index_path} contains zero vectors.")

    for position, chunk in enumerate(metadata):
        missing = [field for field in ("title", "section", "text") if field not in chunk]
        if missing:
            fail(f"Chunk {position} is missing required field(s): {', '.join(missing)}")

    try:
        vectors = index.reconstruct_n(0, index.ntotal)
    except Exception as e:
        fail(f"FAISS index does not support reconstruct_n: {e}")

    vectors = np.ascontiguousarray(vectors, dtype=np.float32)
    if vectors.shape[0] != len(metadata):
        fail(
            "Reconstructed vector count does not match metadata: "
            f"{vectors.shape[0]} vectors vs {len(metadata)} chunks."
        )

    keys = [sha1_text(build_passage_text(chunk)) for chunk in metadata]
    cache: Dict[str, np.ndarray] = {}
    for key, vector in zip(keys, vectors):
        cache[key] = vector

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        cache_path,
        keys=np.array(list(cache.keys()), dtype="U40"),
        vectors=np.vstack([cache[key] for key in cache]).astype(np.float32),
    )

    duplicates = len(keys) - len(cache)
    print(f"[SeedCache] Metadata chunks:      {len(metadata)}")
    print(f"[SeedCache] Index vectors:        {index.ntotal}")
    print(f"[SeedCache] Vector dimension:     {vectors.shape[1]}")
    print(f"[SeedCache] Unique cache keys:    {len(cache)}")
    if duplicates:
        print(f"[SeedCache] Duplicate passages:   {duplicates} (collapsed by identical text)")
    print(f"[SeedCache] Wrote embedding cache: {cache_path}")


if __name__ == "__main__":
    main()
