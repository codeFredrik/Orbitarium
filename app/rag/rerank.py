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
        max_chunks_per_article: int = settings.MAX_CHUNKS_PER_ARTICLE,
    ) -> Tuple[List[Dict[str, Any]], bool, float]:
        """
        Reranks candidate chunks with cross-encoder.

        After scoring, at most ``max_chunks_per_article`` chunks are kept per
        article title (the highest-scored ones) before the final ``top_k`` cut.
        The relevance gate is evaluated on the best raw score across ALL
        candidates, before the per-article cap, so a strong match is never
        hidden by the diversity rule.

        Returns:
            - top_chunks: list of top_k reranked chunks with citation indices [1..k]
            - is_relevant: bool indicating whether best raw score >= threshold
            - top_score: float best raw score across all candidates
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

        # Relevance gate uses the best raw score before any per-article cap.
        top_score = scored_candidates[0]["raw_rerank_score"] if scored_candidates else -999.0
        is_relevant = bool(top_score >= threshold)

        # Keep at most N chunks per article title, highest-scored first.
        if max_chunks_per_article and max_chunks_per_article > 0:
            capped: List[Dict[str, Any]] = []
            per_title: Dict[str, int] = {}
            for chunk in scored_candidates:
                title_key = str(chunk.get("title", "")).strip().lower()
                if per_title.get(title_key, 0) >= max_chunks_per_article:
                    continue
                per_title[title_key] = per_title.get(title_key, 0) + 1
                capped.append(chunk)
            scored_candidates = capped

        # Assign 1-indexed citation numbers [1..top_k]
        top_chunks = scored_candidates[:top_k]
        for idx, chunk in enumerate(top_chunks, start=1):
            chunk["citation_id"] = idx

        return top_chunks, is_relevant, top_score
