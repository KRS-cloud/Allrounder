"""The processing pipeline that runs after a successful upload:

extract text -> detect headings -> detect type -> keywords -> chunks -> (optional) embeddings
"""
import logging

import numpy as np
from flask import current_app

from ...extensions import db
from ...models import DocumentChunk
from ...models.document import STATUS_FAILED, STATUS_READY
from .chunking import build_chunks
from .embeddings import dense_encoder
from .parsers import ExtractionError, extract_blocks
from .storage import embedding_path
from .text_analysis import detect_document_type, extract_keywords, word_count

log = logging.getLogger(__name__)


def process_document(document, data: bytes):
    """Fill in the document's text, metadata and chunks. Never raises: on failure the
    document is marked 'failed' with a message the student can read."""
    try:
        blocks, page_count = extract_blocks(data, document.file_type, current_app.config["MAX_PDF_PAGES"])
        full_text = "\n\n".join(b.text for b in blocks).strip()
        if len(full_text.split()) < 5:
            raise ExtractionError("Almost no text was found in this file.")

        limit = current_app.config["MAX_EXTRACTED_CHARS"]
        if len(full_text) > limit:
            # Be open about it instead of silently cutting: the page shows a notice.
            document.text_truncated = True
            full_text = full_text[:limit]
            kept, total = [], 0
            for b in blocks:
                total += len(b.text) + 2
                if total > limit:
                    break
                kept.append(b)
            blocks = kept

        chunks = build_chunks(blocks)
        if not chunks:
            raise ExtractionError("The text could not be split into readable passages.")

        document.extracted_text = full_text
        document.page_count = page_count
        document.word_count = word_count(full_text)
        document.detected_type, document.detected_type_reason = detect_document_type(full_text, document.file_type)
        document.keywords = extract_keywords([c.text for c in chunks])
        seen, headings = set(), []
        for b in blocks:
            if b.is_heading and b.text.lower() not in seen:
                seen.add(b.text.lower())
                headings.append({"text": b.text[:200], "page": b.page})
        document.headings = headings[:200]

        for i, c in enumerate(chunks):
            db.session.add(DocumentChunk(document=document, chunk_index=i, chunk_text=c.text,
                                         page_number=c.page, section=c.section))

        encode, model_name = dense_encoder()
        if encode is not None:
            db.session.flush()  # we need document.id for the file name
            vectors = np.asarray(encode([c.text for c in chunks]), dtype="float32")
            np.save(embedding_path(document.student_id, document.id), vectors, allow_pickle=False)
            for i, chunk in enumerate(document.chunks):
                chunk.embedding_reference = i
            document.embedding_model = model_name

        document.processing_status = STATUS_READY
        document.error_message = None
    except ExtractionError as exc:
        _fail(document, str(exc))
    except Exception:  # unexpected: log details for the developer, show a safe message
        log.exception("Processing failed for document %s", document.id)
        _fail(document, "Something went wrong while reading this file.")


def _fail(document, message):
    document.chunks = []  # delete-orphan cascade removes any half-made chunks
    document.processing_status = STATUS_FAILED
    document.error_message = message[:500]
