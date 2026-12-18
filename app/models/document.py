"""DocuMind AI tables: uploaded documents and their text chunks.

The file itself is stored on disk (never inside the database); the row keeps
only metadata, the extracted text and a pointer to the file."""
from datetime import datetime, timezone

from ..extensions import db

STATUS_PROCESSING = "processing"
STATUS_READY = "ready"
STATUS_FAILED = "failed"

CATEGORIES = ("notes", "slides", "textbook", "assignment", "question_paper",
              "syllabus", "resume", "marksheet", "other")


class Document(db.Model):
    __tablename__ = "documents"

    id = db.Column(db.Integer, primary_key=True)
    # "student" = the owning user account. Every query filters on this column.
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"),
                           nullable=False, index=True)
    original_name = db.Column(db.String(255), nullable=False)   # cleaned, for display only
    stored_name = db.Column(db.String(64), nullable=False, unique=True)  # random name on disk
    file_type = db.Column(db.String(10), nullable=False)
    file_size = db.Column(db.Integer, nullable=False)
    sha256 = db.Column(db.String(64), nullable=False)
    subject = db.Column(db.String(120))
    category = db.Column(db.String(30), nullable=False, default="other")

    detected_type = db.Column(db.String(30))
    detected_type_reason = db.Column(db.String(255))
    page_count = db.Column(db.Integer)
    word_count = db.Column(db.Integer)
    keywords = db.Column(db.JSON)   # [{"term": str, "score": float}]
    headings = db.Column(db.JSON)   # [{"text": str, "page": int|None}]
    extracted_text = db.Column(db.Text)
    text_truncated = db.Column(db.Boolean, nullable=False, default=False)
    embedding_model = db.Column(db.String(120))  # set only when dense embeddings exist

    processing_status = db.Column(db.String(20), nullable=False, default=STATUS_PROCESSING)
    error_message = db.Column(db.String(500))
    upload_date = db.Column(db.DateTime(timezone=True), nullable=False,
                            default=lambda: datetime.now(timezone.utc), index=True)

    chunks = db.relationship("DocumentChunk", back_populates="document",
                             cascade="all, delete-orphan", passive_deletes=True,
                             order_by="DocumentChunk.chunk_index")

    __table_args__ = (
        # The same student uploading the same file twice is detected, not processed twice.
        db.UniqueConstraint("student_id", "sha256", name="uq_documents_student_sha256"),
        db.CheckConstraint("file_type IN ('pdf', 'docx', 'pptx', 'txt')", name="ck_documents_file_type"),
        db.CheckConstraint("processing_status IN ('processing', 'ready', 'failed')",
                           name="ck_documents_status"),
    )

    @property
    def is_ready(self):
        return self.processing_status == STATUS_READY

    @property
    def size_label(self):
        size = self.file_size or 0
        if size >= 1024 * 1024:
            return f"{size / (1024 * 1024):.1f} MB"
        return f"{max(1, round(size / 1024))} KB"


class DocumentChunk(db.Model):
    __tablename__ = "document_chunks"

    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey("documents.id", ondelete="CASCADE"),
                            nullable=False, index=True)
    chunk_index = db.Column(db.Integer, nullable=False)
    chunk_text = db.Column(db.Text, nullable=False)
    page_number = db.Column(db.Integer)          # PDF page or PPTX slide; None for DOCX/TXT
    section = db.Column(db.String(255))          # nearest heading above this chunk
    embedding_reference = db.Column(db.Integer)  # row in the document's embedding file

    document = db.relationship("Document", back_populates="chunks")

    __table_args__ = (
        db.UniqueConstraint("document_id", "chunk_index", name="uq_chunks_doc_index"),
    )

    @property
    def location_label(self):
        parts = []
        if self.page_number:
            label = "Slide" if self.document.file_type == "pptx" else "Page"
            parts.append(f"{label} {self.page_number}")
        if self.section:
            parts.append(f"“{self.section[:60]}”")
        return " · ".join(parts) or f"Part {self.chunk_index + 1}"
