"""History of AI results (summaries, quizzes, answers) shared by all modules."""
from datetime import datetime, timezone

from ..extensions import db


class AIAnalysisHistory(db.Model):
    __tablename__ = "ai_analysis_history"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"),
                           nullable=False, index=True)
    module_name = db.Column(db.String(30), nullable=False)    # documind / edupredict / careermap
    analysis_type = db.Column(db.String(30), nullable=False)  # summary / quiz / qa ...
    document_id = db.Column(db.Integer, db.ForeignKey("documents.id", ondelete="CASCADE"),
                            index=True)
    title = db.Column(db.String(255))
    method = db.Column(db.String(30), nullable=False)          # "llm" or "extractive"
    result = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False,
                           default=lambda: datetime.now(timezone.utc), index=True)

    document = db.relationship("Document")

    @property
    def method_label(self):
        return {"llm": "AI model (LLM)", "rules": "Rule-based (no LLM)"}.get(self.method, "Extractive (no LLM)")
