"""
RAG Engine - Cross-Encoder Reranker Module
Reranks hybrid candidate chunks using BAAI/bge-reranker-base
(or fallback to cross-encoder/ms-marco-MiniLM-L-6-v2 on CPU),
and gates relevance based on a calibrated threshold.
"""

from typing import List, Dict, Any, Tuple
import torch
import numpy as np
from sentence_transformers import CrossEncoder

from app.config import settings

# Inject system certificate store for Windows SSL reliability
try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass


def sigmoid(x: float) -> float:
    return float(1.0 / (1.0 + np.exp(-x)))


class RerankerService:
    _instance = None

    def __init__(self, model_name: str = settings.RERANKER_MODEL_NAME):
        torch.set_num_threads(4)
        print(f"[Rerank] Initializing reranker model: {model_name} on CPU...")
        try:
            self.model = CrossEncoder(model_name, device="cpu")
            self.model_name = model_name
        except Exception as e:
            print(f"[Rerank] Failed to load {model_name}: {e}. Falling back to {settings.RERANKER_FALLBACK_MODEL_NAME}")
            self.model = CrossEncoder(settings.RERANKER_FALLBACK_MODEL_NAME, device="cpu")
            self.model_name = settings.RERANKER_FALLBACK_MODEL_NAME
        print(f"[Rerank] Reranker model {self.model_name} initialized.")

    @classmethod
    def get_instance(cls) -> "RerankerService":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def rerank(
        self,
        query: str,
        candidates: List[Dict[str, Any]],
        top_k: int = settings.TOP_K_RERANK,
        threshold: float = settings.RELEVANCE_THRESHOLD,
    ) -> Tuple[List[Dict[str, Any]], bool, float]:
        """
        Reranks candidate chunks with cross-encoder.
        Returns:
            - top_chunks: list of top_k reranked chunks with citation indices [1..k]
            - is_relevant: bool indicating whether top rerank score >= threshold
            - top_score: float score of the best chunk
        """
        if not candidates:
            return [], False, 0.0

        pairs = [
            [query, f"Title: {c['title']} | Section: {c['section']}\n{c['text']}"]
            for c in candidates
        ]

        with torch.inference_mode():
            raw_scores = self.model.predict(pairs, show_progress_bar=False)

        # Handle single candidate scalar vs array
        if np.isscalar(raw_scores):
            raw_scores = [float(raw_scores)]
        else:
            raw_scores = [float(s) for s in raw_scores]

        scored_candidates = []
        for cand, raw_s in zip(candidates, raw_scores):
            norm_s = sigmoid(raw_s)
            c_copy = dict(cand)
            c_copy["raw_rerank_score"] = raw_s
            c_copy["rerank_score"] = norm_s
            scored_candidates.append(c_copy)

        # Sort by rerank score descending
        scored_candidates.sort(key=lambda x: x["raw_rerank_score"], reverse=True)

        top_score = scored_candidates[0]["raw_rerank_score"] if scored_candidates else -999.0
        is_relevant = bool(top_score >= threshold)

        # Assign 1-indexed citation numbers [1..top_k]
        top_chunks = scored_candidates[:top_k]
        for idx, chunk in enumerate(top_chunks, start=1):
            chunk["citation_id"] = idx

        return top_chunks, is_relevant, top_score
