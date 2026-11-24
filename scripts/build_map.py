#!/usr/bin/env python
"""
Build a 3D UMAP projection of the chunk embeddings for the Orbitarium star map.

Reads <data-dir>/index.faiss and <data-dir>/metadata.json, projects every
vector to three dimensions with UMAP, normalizes each axis to [-1, 1], and
writes a compact columnar <data-dir>/map.json consumed by GET /api/map.

Row i in every per-chunk array corresponds to chunk_id i in metadata/FAISS.

Usage:
    python scripts/build_map.py [--data-dir PATH] [--seed 42]
"""

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.config import settings
from app.domain import get_domain


def _resolve_data_dir(raw: str) -> Path:
    path = Path(raw)
    if not path.is_absolute():
        path = ROOT_DIR / path
    return path


def _coerce_year(value: Any) -> Optional[int]:
    """Return an integer year, or None when the value is missing/invalid."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _normalize_axis(values: np.ndarray) -> np.ndarray:
    """Linearly scale one axis to [-1, 1] (flat axes become all zeros)."""
    lo = float(values.min())
    hi = float(values.max())
    if hi - lo < 1e-12:
        return np.zeros_like(values, dtype=np.float64)
    return 2.0 * (values - lo) / (hi - lo) - 1.0


def _neighbor_purity(
    coords: np.ndarray,
    categories: List[str],
    k: int = 10,
) -> tuple[float, Dict[str, float]]:
    """Mean fraction of each point's k nearest 3D neighbors sharing its category."""
    from sklearn.neighbors import NearestNeighbors

    n = len(coords)
    if n == 0:
        return 0.0, {}

    k_eff = min(k + 1, n)
    neighbors = NearestNeighbors(n_neighbors=k_eff, metric="euclidean")
    neighbors.fit(coords)
    _, neighbor_indices = neighbors.kneighbors(coords)

    # The first column is the point itself; drop it when another point exists.
    if k_eff > 1:
        neighbor_indices = neighbor_indices[:, 1:]

    purity = np.zeros(n, dtype=np.float64)
    if neighbor_indices.shape[1] > 0:
        for i in range(n):
            same = sum(
                1
                for neighbor in neighbor_indices[i]
                if categories[int(neighbor)] == categories[i]
            )
            purity[i] = same / neighbor_indices.shape[1]

    per_category: Dict[str, float] = {}
    for category in sorted(set(categories)):
        mask = np.array(
            [i for i, value in enumerate(categories) if value == category],
            dtype=np.int64,
        )
        per_category[category] = float(purity[mask].mean())
    return float(purity.mean()), per_category


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build the 3D UMAP projection used by GET /api/map.",
    )
    parser.add_argument(
        "--data-dir",
        default=str(settings.DATA_DIR),
        help="Directory containing metadata.json and index.faiss (default: settings.DATA_DIR)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="UMAP random_state seed (default: 42)",
    )
    args = parser.parse_args()

    data_dir = _resolve_data_dir(args.data_dir)
    metadata_path = data_dir / "metadata.json"
    index_path = data_dir / "index.faiss"
    map_path = data_dir / "map.json"

    if not metadata_path.exists() or not index_path.exists():
        raise SystemExit(
            f"FATAL: expected {metadata_path} and {index_path}. "
            "Run `python scripts/ingest.py` first."
        )

    metadata: List[Dict[str, Any]] = json.loads(
        metadata_path.read_text(encoding="utf-8")
    )

    import faiss

    index = faiss.read_index(str(index_path))
    if index.ntotal != len(metadata):
        raise SystemExit(
            f"FATAL: FAISS index has {index.ntotal} vectors but metadata.json "
            f"has {len(metadata)} rows. Re-run `python scripts/ingest.py`."
        )

    vectors = np.asarray(index.reconstruct_n(0, index.ntotal), dtype=np.float32)
    if vectors.shape != (len(metadata), index.d):
        raise SystemExit(
            f"FATAL: reconstructed vectors have shape {vectors.shape}, expected "
            f"({len(metadata)}, {index.d})."
        )

    # Guarantee the row-index == chunk_id contract used by the map payload.
    for i, chunk in enumerate(metadata):
        chunk_id = chunk.get("id", i)
        if chunk_id != i:
            raise SystemExit(
                f"FATAL: metadata row {i} has id {chunk_id!r}; row i must equal "
                "chunk_id i."
            )

    import umap

    print(
        f"[Map] Projecting {len(metadata)} vectors ({index.d}-d) to 3D with UMAP "
        f"(n_neighbors=15, min_dist=0.1, metric=cosine, seed={args.seed})..."
    )
    started = time.time()
    reducer = umap.UMAP(
        n_components=3,
        n_neighbors=15,
        min_dist=0.1,
        metric="cosine",
        random_state=args.seed,
    )
    embedding = reducer.fit_transform(vectors)
    if embedding.shape != (len(metadata), 3):
        raise SystemExit(
            f"FATAL: UMAP returned shape {embedding.shape}, expected "
            f"({len(metadata)}, 3)."
        )
    print(f"[Map] UMAP completed in {time.time() - started:.1f}s")

    # Normalize each axis to [-1, 1], then round to 4 decimals.
    coords = np.column_stack(
        [_normalize_axis(embedding[:, axis]) for axis in range(3)]
    )
    coords = np.clip(np.round(coords, 4), -1.0, 1.0)

    # Unique titles in stable sorted order; title_idx points into this list.
    titles = sorted({str(chunk.get("title", "")) for chunk in metadata})
    title_to_idx = {title: i for i, title in enumerate(titles)}
    title_idx = [
        title_to_idx[str(chunk.get("title", ""))] for chunk in metadata
    ]

    # Resolve facet columns from the active domain instead of hardcoding names.
    domain = get_domain()
    facet_fields = [facet.metadata_field for facet in domain.facets]
    if len(facet_fields) < 2:
        raise SystemExit(
            f"FATAL: domain '{domain.app.name}' defines {len(facet_fields)} "
            "facet(s); the map needs two (category, agency)."
        )
    category_field, agency_field = facet_fields[0], facet_fields[1]

    categories = [
        str(chunk.get(category_field, "") or "") for chunk in metadata
    ]
    agencies = [str(chunk.get(agency_field, "") or "") for chunk in metadata]
    years = [_coerce_year(chunk.get(settings.YEAR_FIELD)) for chunk in metadata]

    rows_by_title: Dict[str, List[int]] = defaultdict(list)
    for i, chunk in enumerate(metadata):
        rows_by_title[str(chunk.get("title", ""))].append(i)

    article_centroids: List[Dict[str, Any]] = []
    for title in titles:
        rows = rows_by_title[title]
        category_counts = Counter(categories[i] for i in rows)
        dominant_category = sorted(
            category_counts.items(), key=lambda item: (-item[1], item[0])
        )[0][0]
        article_centroids.append(
            {
                "title": title,
                "x": round(float(coords[rows, 0].mean()), 4),
                "y": round(float(coords[rows, 1].mean()), 4),
                "z": round(float(coords[rows, 2].mean()), 4),
                "count": len(rows),
                "category": dominant_category,
            }
        )

    payload = {
        "version": 1,
        "n": len(metadata),
        "x": coords[:, 0].tolist(),
        "y": coords[:, 1].tolist(),
        "z": coords[:, 2].tolist(),
        "title_idx": title_idx,
        "titles": titles,
        "category": categories,
        "agency": agencies,
        "year": years,
        "article_centroids": article_centroids,
    }

    map_path.write_text(
        json.dumps(payload, separators=(",", ":")),
        encoding="utf-8",
    )

    mean_purity, per_category = _neighbor_purity(coords, categories, k=10)
    print(
        f"[Map] Neighbor purity (10-NN, shared category): "
        f"mean={mean_purity:.4f}"
    )
    for category in sorted(per_category):
        count = sum(1 for value in categories if value == category)
        print(
            f"       {category}: {per_category[category]:.4f} "
            f"(n={count})"
        )

    size = map_path.stat().st_size
    print(f"[Map] Wrote {map_path}")
    print(
        f"[Map] File size: {size:,} bytes "
        f"({size / 1024:.1f} KiB / {size / (1024 * 1024):.2f} MiB)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
