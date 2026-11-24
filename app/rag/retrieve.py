"""
RAG Engine - Hybrid Retrieval Module
Combines dense FAISS cosine search with sparse BM25 keyword search,
merging candidates via Reciprocal Rank Fusion (RRF) and supporting
era and region metadata filtering.
"""

import re
import json
import pickle
from pathlib import Path
from typing import List, Dict, Any, Optional

import numpy as np
import faiss
from rank_bm25 import BM25Okapi

from app.config import settings
from app.rag.embed import EmbeddingService


def tokenize(text: str) -> List[str]:
    """Lightweight alphanumeric tokenizer matching ingestion."""
    return re.findall(r"\b[a-zA-Z0-9]{2,}\b", text.lower())


def coerce_year(value: Any) -> Optional[int]:
    """Return an integer year from metadata, or None when absent/invalid."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def year_passes(
    chunk: Dict[str, Any],
    year_field: str,
    year_min: Optional[int] = None,
    year_max: Optional[int] = None,
) -> bool:
    """
    Year filter rule: a chunk passes when its year is null (unknown date) or
    when it falls inside the inclusive [year_min, year_max] range.
    """
    if year_min is None and year_max is None:
        return True
    year = coerce_year(chunk.get(year_field))
    if year is None:
        return True
    if year_min is not None and year < year_min:
        return False
    if year_max is not None and year > year_max:
        return False
    return True


class HybridRetriever:
    _instance = None

    def __init__(self, data_dir: Path = settings.DATA_DIR):
        self.data_dir = data_dir
        self.embed_service = EmbeddingService.get_instance()
        self._load_data()

    @classmethod
    def get_instance(cls) -> "HybridRetriever":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _load_data(self):
        metadata_path = self.data_dir / "metadata.json"
        index_path = self.data_dir / "index.faiss"
        bm25_path = self.data_dir / "bm25.pkl"

        if not (metadata_path.exists() and index_path.exists() and bm25_path.exists()):
            raise FileNotFoundError(
                f"Data artifacts missing in {self.data_dir}. Run `python scripts/ingest.py` first."
            )

        print(f"[Retrieve] Loading metadata from {metadata_path}...")
        with open(metadata_path, "r", encoding="utf-8") as f:
            self.metadata: List[Dict[str, Any]] = json.load(f)

        print(f"[Retrieve] Loading FAISS index from {index_path}...")
        self.faiss_index = faiss.read_index(str(index_path))

        print(f"[Retrieve] Loading BM25 index from {bm25_path}...")
        with open(bm25_path, "rb") as f:
            bm25_data = pickle.load(f)
            self.bm25: BM25Okapi = bm25_data["bm25"]

        print(f"[Retrieve] Loaded {len(self.metadata)} chunks into hybrid retriever.")

    def search_dense(self, query: str, top_k: int = settings.DENSE_TOP_K) -> List[int]:
        """Performs dense inner-product vector search on normalized BGE embeddings."""
        query_vector = self.embed_service.embed_query(query)
        # Reshape to (1, D) for FAISS
        query_vector = np.expand_dims(query_vector, axis=0)
        _, indices = self.faiss_index.search(query_vector, min(top_k, self.faiss_index.ntotal))
        return [int(idx) for idx in indices[0] if idx != -1]

    def search_sparse(self, query: str, top_k: int = settings.SPARSE_TOP_K) -> List[int]:
        """Performs sparse keyword search using BM25."""
        query_tokens = tokenize(query)
        if not query_tokens:
            return []
        scores = self.bm25.get_scores(query_tokens)
        top_indices = np.argsort(scores)[::-1][:top_k]
        return [int(idx) for idx in top_indices if scores[idx] > 0]

    def _passes_filters(
        self,
        chunk: Dict[str, Any],
        active_filters: Dict[str, str],
        year_min: Optional[int],
        year_max: Optional[int],
    ) -> bool:
        """Apply facet value filters and the inclusive year-range rule."""
        for field, wanted in active_filters.items():
            if str(chunk.get(field, "")).lower() != str(wanted).lower():
                return False
        return year_passes(chunk, settings.YEAR_FIELD, year_min, year_max)

    def retrieve(
        self,
        query: str,
        filters: Optional[Dict[str, Optional[str]]] = None,
        top_k: int = settings.TOP_K_RETRIEVAL,
        rrf_k: int = settings.RRF_K,
        year_min: Optional[int] = None,
        year_max: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Executes hybrid retrieval:
        1. Dense FAISS search (DENSE_TOP_K candidates)
        2. Sparse BM25 search (SPARSE_TOP_K candidates)
        3. Optional facet/year filtering of both candidate lists
        4. Reciprocal Rank Fusion (RRF) over the surviving candidates
        5. Return top_k fused candidate chunks

        Filters are applied before RRF so excluded chunks cannot occupy ranks
        that the surviving candidates should compete for. Unknown dates (null
        year) always pass the year rule.
        """
        dense_candidates = self.search_dense(query, top_k=settings.DENSE_TOP_K)
        sparse_candidates = self.search_sparse(query, top_k=settings.SPARSE_TOP_K)

        active_filters = {
            field: value
            for field, value in (filters or {}).items()
            if value and str(value).lower() != "all"
        }
        has_filters = bool(active_filters) or year_min is not None or year_max is not None

        if has_filters:
            dense_candidates = [
                doc_id
                for doc_id in dense_candidates
                if self._passes_filters(
                    self.metadata[doc_id], active_filters, year_min, year_max
                )
            ]
            sparse_candidates = [
                doc_id
                for doc_id in sparse_candidates
                if self._passes_filters(
                    self.metadata[doc_id], active_filters, year_min, year_max
                )
            ]

        rrf_scores: Dict[int, float] = {}

        # Dense RRF scoring
        for rank, doc_id in enumerate(dense_candidates):
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + (1.0 / (rrf_k + rank + 1))

        # Sparse RRF scoring
        for rank, doc_id in enumerate(sparse_candidates):
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + (1.0 / (rrf_k + rank + 1))

        # Sort all candidates by RRF score descending
        sorted_ids = sorted(rrf_scores.keys(), key=lambda doc_id: rrf_scores[doc_id], reverse=True)

        results = []
        for doc_id in sorted_ids[:top_k]:
            chunk_copy = dict(self.metadata[doc_id])
            chunk_copy["rrf_score"] = rrf_scores[doc_id]
            results.append(chunk_copy)

        return results
