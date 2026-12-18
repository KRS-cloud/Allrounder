"""All-in-one learning: shared chapter content cache and personal study plans."""
from datetime import datetime, timezone

from ..extensions import db


def _now():
    return datetime.now(timezone.utc)


class ChapterContent(db.Model):
    """AI study material for one syllabus chapter (summary, important questions, quiz, mind map...).

    It is generic (not about any one student), so it is shared: the first student who asks pays
    for the AI call, everyone after that gets the saved copy. No personal data is stored here."""
    __tablename__ = "chapter_contents"

    id = db.Column(db.Integer, primary_key=True)
    chapter_key = db.Column(db.String(300), nullable=False, index=True)  # track/subject-slug/chapter-number
    kind = db.Column(db.String(30), nullable=False)                     # summary / important / quiz / mindmap / flowchart
    method = db.Column(db.String(30), nullable=False)                   # "llm" or "rules"
    result = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_now)

    __table_args__ = (db.UniqueConstraint("chapter_key", "kind", name="uq_chapter_content"),)

    @property
    def method_label(self):
        return {"llm": "AI model (LLM)", "rules": "Rule-based (no LLM)"}.get(self.method, self.method)


class StudyPlan(db.Model):
    """A day-by-day study plan made by the study planner. Private to one student."""
    __tablename__ = "study_plans"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    exam_date = db.Column(db.Date, nullable=False)
    hours_per_day = db.Column(db.Float, nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_now)

    tasks = db.relationship("StudyTask", back_populates="plan", cascade="all, delete-orphan",
                            passive_deletes=True, order_by="(StudyTask.day, StudyTask.position)")

    __table_args__ = (db.CheckConstraint("hours_per_day > 0 AND hours_per_day <= 16", name="ck_plan_hours"),)

    @property
    def progress(self):
        total = len(self.tasks)
        return round(sum(1 for t in self.tasks if t.done) * 100 / total) if total else 0


class StudyTask(db.Model):
    __tablename__ = "study_tasks"

    id = db.Column(db.Integer, primary_key=True)
    plan_id = db.Column(db.Integer, db.ForeignKey("study_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    day = db.Column(db.Date, nullable=False)
    position = db.Column(db.SmallInteger, nullable=False, default=0)
    subject = db.Column(db.String(120), nullable=False)
    title = db.Column(db.String(255), nullable=False)
    kind = db.Column(db.String(20), nullable=False, default="study")  # study / revise / practice / rest
    minutes = db.Column(db.SmallInteger, nullable=False, default=60)
    chapter_url = db.Column(db.String(300))  # link to the syllabus chapter page, when known
    done = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

    plan = db.relationship("StudyPlan", back_populates="tasks")
