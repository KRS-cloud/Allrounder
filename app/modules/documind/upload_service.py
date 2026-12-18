"""One upload path shared by DocuMind (notes) and CareerMap (resumes), so every file
gets exactly the same safety checks and processing."""
import hashlib
import logging

from flask import current_app
from sqlalchemy import func

from ...extensions import db
from ...models import Document
from ...models.document import STATUS_PROCESSING
from .processing import process_document
from .storage import new_stored_name, save_file
from .validation import UploadError, clean_display_name, validate_upload

log = logging.getLogger(__name__)


def handle_upload(student_id, storage, subject=None, category="other", allowed=None):
    """Return (document, duplicate). Raises UploadError with a safe message."""
    cfg = current_app.config
    data = storage.read(cfg["MAX_CONTENT_LENGTH"] + 1)
    ext = validate_upload(storage.filename, data, allowed or cfg["ALLOWED_EXTENSIONS"], cfg["MAX_CONTENT_LENGTH"])

    count, used = db.session.query(func.count(Document.id), func.coalesce(func.sum(Document.file_size), 0)) \
        .filter(Document.student_id == student_id).one()
    if count >= cfg["MAX_DOCUMENTS_PER_STUDENT"]:
        raise UploadError("You have reached the maximum number of documents. Delete some first.")
    if used + len(data) > cfg["MAX_STORAGE_PER_STUDENT"]:
        raise UploadError("You have used all your storage space. Delete some documents first.")

    digest = hashlib.sha256(data).hexdigest()
    existing = Document.query.filter_by(student_id=student_id, sha256=digest).first()
    if existing:
        return existing, True

    document = Document(student_id=student_id, original_name=clean_display_name(storage.filename),
                        stored_name=new_stored_name(ext), file_type=ext, file_size=len(data), sha256=digest,
                        subject=(subject or "").strip() or None, category=category,
                        processing_status=STATUS_PROCESSING)
    db.session.add(document)
    db.session.flush()
    try:
        save_file(student_id, document.stored_name, data)
    except OSError as exc:
        db.session.rollback()
        log.exception("Could not save upload")
        raise UploadError("The file could not be saved. Please try again.") from exc
    process_document(document, data)
    db.session.commit()
    return document, False
