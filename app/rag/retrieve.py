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

    def retrieve(
        self,
        query: str,
        filters: Optional[Dict[str, Optional[str]]] = None,
        top_k: int = settings.TOP_K_RETRIEVAL,
        rrf_k: int = settings.RRF_K,
    ) -> List[Dict[str, Any]]:
        """
        Executes hybrid retrieval:
        1. Dense FAISS search (DENSE_TOP_K candidates)
        2. Sparse BM25 search (SPARSE_TOP_K candidates)
        3. Reciprocal Rank Fusion (RRF)
        4. Optional metadata filtering keyed by facet metadata_field
        5. Return top_k fused candidate chunks
        """
        dense_candidates = self.search_dense(query, top_k=settings.DENSE_TOP_K)
        sparse_candidates = self.search_sparse(query, top_k=settings.SPARSE_TOP_K)

        rrf_scores: Dict[int, float] = {}

        # Dense RRF scoring
        for rank, doc_id in enumerate(dense_candidates):
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + (1.0 / (rrf_k + rank + 1))

        # Sparse RRF scoring
        for rank, doc_id in enumerate(sparse_candidates):
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + (1.0 / (rrf_k + rank + 1))

        # Sort all candidates by RRF score descending
        sorted_ids = sorted(rrf_scores.keys(), key=lambda doc_id: rrf_scores[doc_id], reverse=True)

        active_filters = {
            field: value
            for field, value in (filters or {}).items()
            if value and value.lower() != "all"
        }

        results = []
        for doc_id in sorted_ids:
            chunk = self.metadata[doc_id]

            # Filter on each facet's configured metadata_field (never literals).
            if any(
                str(chunk.get(field, "")).lower() != str(wanted).lower()
                for field, wanted in active_filters.items()
            ):
                continue

            chunk_copy = dict(chunk)
            chunk_copy["rrf_score"] = rrf_scores[doc_id]
            results.append(chunk_copy)

            if len(results) >= top_k:
                break

        # Fallback if strict filter eliminated too many results
        if not results and active_filters:
            for doc_id in sorted_ids[:top_k]:
                chunk_copy = dict(self.metadata[doc_id])
                chunk_copy["rrf_score"] = rrf_scores[doc_id]
                results.append(chunk_copy)

        return results
