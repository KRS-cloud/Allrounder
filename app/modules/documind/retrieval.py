"""Find the passages of a student's OWN documents that best match a question.

Data isolation: the chunk query always filters on Document.student_id, so one
student's documents can never be searched for another student.

Two methods:
- dense:  Sentence Transformer vectors + FAISS inner-product search (meaning-based)
- tfidf:  TF-IDF vectors + cosine similarity (keyword-based, default)
Passages below a minimum similarity are dropped: if nothing is left, the caller
must say "not found in your documents" instead of guessing.
"""
import os
from dataclasses import dataclass

import numpy as np
from flask import current_app
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from ...models import Document, DocumentChunk
from ...models.document import STATUS_READY
from .embeddings import dense_encoder, normalize
from .storage import embedding_path
from .text_analysis import STOP_WORDS


@dataclass
class Hit:
    chunk: DocumentChunk
    score: float


def _student_chunks(student_id, document_ids=None):
    query = (DocumentChunk.query.join(Document)
             .filter(Document.student_id == student_id,
                     Document.processing_status == STATUS_READY))
    if document_ids:
        query = query.filter(Document.id.in_(document_ids))
    return query.order_by(DocumentChunk.document_id, DocumentChunk.chunk_index).all()


def top_k(matrix: np.ndarray, query_vec: np.ndarray, k: int):
    """Return [(row, score)] using FAISS when installed, else NumPy (same result)."""
    k = min(k, matrix.shape[0])
    if k == 0:
        return []
    try:
        import faiss

        index = faiss.IndexFlatIP(matrix.shape[1])
        index.add(np.ascontiguousarray(matrix, dtype="float32"))
        scores, rows = index.search(np.ascontiguousarray(query_vec.reshape(1, -1), dtype="float32"), k)
        return [(int(r), float(s)) for r, s in zip(rows[0], scores[0]) if r >= 0]
    except ImportError:
        scores = matrix @ query_vec.reshape(-1)
        rows = np.argsort(-scores)[:k]
        return [(int(r), float(scores[r])) for r in rows]


def _dense_matrix(chunks, model_name):
    """Load saved embeddings for these chunks, or None if any document lacks them."""
    by_doc = {}
    for chunk in chunks:
        by_doc.setdefault(chunk.document, []).append(chunk)
    rows = []
    for doc, doc_chunks in by_doc.items():
        path = embedding_path(doc.student_id, doc.id)
        if doc.embedding_model != model_name or not os.path.exists(path):
            return None
        vectors = np.load(path, allow_pickle=False)
        for chunk in doc_chunks:
            ref = chunk.embedding_reference
            if ref is None or ref >= len(vectors):
                return None
            rows.append(vectors[ref])
    return np.vstack(rows) if rows else None


def search(student_id, query: str, k: int = 5, document_ids=None):
    """Return (hits, method). Hits are sorted best first and above the relevance threshold."""
    chunks = _student_chunks(student_id, document_ids)
    if not chunks or not (query or "").strip():
        return [], "none"

    encode, model_name = dense_encoder()
    if encode is not None:
        matrix = _dense_matrix(chunks, model_name)
        if matrix is not None:
            qvec = normalize(encode([query]))[0]
            threshold = current_app.config["MIN_RELEVANCE_DENSE"]
            hits = [Hit(chunks[r], s) for r, s in top_k(normalize(matrix), qvec, k) if s >= threshold]
            return hits, "dense"

    vectorizer = TfidfVectorizer(stop_words=STOP_WORDS, sublinear_tf=True, ngram_range=(1, 2))
    try:
        matrix = vectorizer.fit_transform([c.chunk_text for c in chunks])
    except ValueError:
        return [], "tfidf"
    qvec = vectorizer.transform([query])
    if qvec.nnz == 0:  # none of the question's words appear anywhere
        return [], "tfidf"
    scores = linear_kernel(qvec, matrix).ravel()
    threshold = current_app.config["MIN_RELEVANCE_TFIDF"]
    order = np.argsort(-scores)[:k]
    return [Hit(chunks[i], float(scores[i])) for i in order if scores[i] >= threshold], "tfidf"
