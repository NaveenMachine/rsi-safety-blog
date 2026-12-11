"""Embedding utilities for taxonomy merging.

Uses SentenceTransformer (all-MiniLM-L6-v2) to compute text embeddings.
"""
import numpy as np
from sentence_transformers import SentenceTransformer

_model = None

def get_model():
    """Load and cache the SentenceTransformer model."""
    global _model
    if _model is None:
        _model = SentenceTransformer('all-MiniLM-L6-v2')
    return _model

def encode_texts(texts, batch_size=128, show_progress=False):
    """Encode a list of texts into normalized embeddings."""
    model = get_model()
    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=show_progress,
        normalize_embeddings=True
    )
    return embeddings

def cosine_similarity_matrix(embeddings):
    """Compute cosine similarity matrix from normalized embeddings."""
    return embeddings @ embeddings.T
