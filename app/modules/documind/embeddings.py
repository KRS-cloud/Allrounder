"""Optional dense embeddings with Sentence Transformers.

Default backend is "tfidf" (keyword-based, no download, works offline).
Set EMBEDDING_BACKEND=sentence-transformers to use meaning-based embeddings.
If the package or model is not available, the app logs a warning and falls
back to TF-IDF instead of crashing."""
import logging

import numpy as np
from flask import current_app

log = logging.getLogger(__name__)
_MODEL_CACHE = {}


def dense_encoder():
    """Return (encode_function, model_name) or (None, None) when dense search is off."""
    override = current_app.config.get("DENSE_ENCODER")  # used by tests
    if override is not None:
        return override, current_app.config.get("EMBEDDING_MODEL")
    if current_app.config.get("EMBEDDING_BACKEND") != "sentence-transformers":
        return None, None
    name = current_app.config["EMBEDDING_MODEL"]
    model = _MODEL_CACHE.get(name)
    if model is None:
        try:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(name)
        except Exception as exc:  # package missing, no internet for first download, etc.
            log.warning("Sentence Transformers unavailable (%s). Falling back to TF-IDF.", exc)
            return None, None
        _MODEL_CACHE[name] = model

    def encode(texts):
        vectors = model.encode(list(texts), batch_size=32, show_progress_bar=False,
                               normalize_embeddings=True)
        return np.asarray(vectors, dtype="float32")

    return encode, name


def normalize(matrix):
    matrix = np.asarray(matrix, dtype="float32")
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return matrix / norms
