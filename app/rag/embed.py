"""
RAG Engine - Embedding Module
Encapsulates BAAI/bge-base-en-v1.5 sentence embeddings.
Applies BGE query instruction prefix for query vectorization.
"""

from typing import List, Union
import torch
import numpy as np
from sentence_transformers import SentenceTransformer
from app.config import settings

# Inject system certificate store for Windows SSL reliability
try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class EmbeddingService:
    _instance = None

    def __init__(self, model_name: str = settings.EMBEDDING_MODEL_NAME):
        torch.set_num_threads(4)
        print(f"[Embed] Initializing embedding model: {model_name} on CPU...")
        self.model = SentenceTransformer(model_name, device="cpu")
        print("[Embed] Model initialized successfully.")

    @classmethod
    def get_instance(cls) -> "EmbeddingService":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def embed_query(self, query: str) -> np.ndarray:
        """
        Embeds a single user query with the required BGE search instruction prefix.
        Returns a normalized 1D float32 numpy array.
        """
        prefixed = BGE_QUERY_PREFIX + query.strip()
        with torch.inference_mode():
            emb = self.model.encode(
                prefixed,
                show_progress_bar=False,
                normalize_embeddings=True
            )
        return np.ascontiguousarray(emb, dtype=np.float32)

    def embed_passages(self, passages: List[str], batch_size: int = 32) -> np.ndarray:
        """
        Embeds passages (without query prefix) with L2 normalization.
        """
        with torch.inference_mode():
            embs = self.model.encode(
                passages,
                batch_size=batch_size,
                show_progress_bar=False,
                normalize_embeddings=True
            )
        return np.ascontiguousarray(embs, dtype=np.float32)
