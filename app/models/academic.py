"""EduPredict tables: a student's subjects and the marks for each subject.

Kept completely separate from document content (integration rule)."""
from datetime import datetime, timezone

from ..extensions import db


class Subject(db.Model):
    __tablename__ = "subjects"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_name = db.Column(db.String(120), nullable=False)
    subject_code = db.Column(db.String(30))
    semester = db.Column(db.SmallInteger, nullable=False)
    credits = db.Column(db.Float, nullable=False, default=3)

    record = db.relationship("AcademicRecord", back_populates="subject", uselist=False,
                             cascade="all, delete-orphan", passive_deletes=True)

    __table_args__ = (
        db.UniqueConstraint("student_id", "subject_name", "semester", name="uq_subject_student_name_sem"),
        db.CheckConstraint("semester BETWEEN 1 AND 12", name="ck_subject_semester"),
        db.CheckConstraint("credits > 0 AND credits <= 30", name="ck_subject_credits"),
    )


class AcademicRecord(db.Model):
    __tablename__ = "academic_records"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id", ondelete="CASCADE"),
                           nullable=False, unique=True)
    internal_marks = db.Column(db.Float)
    internal_max = db.Column(db.Float, nullable=False, default=30)
    external_marks = db.Column(db.Float)       # empty until the final exam result is out
    external_max = db.Column(db.Float, nullable=False, default=70)
    assignment_marks = db.Column(db.Float)
    assignment_max = db.Column(db.Float)
    attendance = db.Column(db.Float)           # percent
    academic_year = db.Column(db.String(9))    # e.g. 2025-26
    updated_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    subject = db.relationship("Subject", back_populates="record")

    __table_args__ = (
        db.CheckConstraint("internal_marks IS NULL OR (internal_marks >= 0 AND internal_marks <= internal_max)",
                           name="ck_record_internal"),
        db.CheckConstraint("external_marks IS NULL OR (external_marks >= 0 AND external_marks <= external_max)",
                           name="ck_record_external"),
        db.CheckConstraint("attendance IS NULL OR (attendance >= 0 AND attendance <= 100)", name="ck_record_attendance"),
    )

    # "total_marks" in the blueprint is calculated, not stored, so it can never be out of date.
    @property
    def total_marks(self):
        parts = [(self.internal_marks, self.internal_max), (self.external_marks, self.external_max),
                 (self.assignment_marks, self.assignment_max)]
        got = [p for p in parts if p[0] is not None and p[1]]
        return sum(p[0] for p in got) if got else None
