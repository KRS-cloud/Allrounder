"""CareerMap AI tables: skills, career profiles, resumes, recommendations, roadmaps, progress."""
from datetime import datetime, timezone

from ..extensions import db


def _now():
    return datetime.now(timezone.utc)


class Skill(db.Model):
    __tablename__ = "skills"
    id = db.Column(db.Integer, primary_key=True)
    skill_name = db.Column(db.String(80), nullable=False, unique=True)
    category = db.Column(db.String(30), nullable=False)
    aliases = db.Column(db.JSON, nullable=False, default=list)


LEVELS = {1: "Beginner", 2: "Intermediate", 3: "Advanced"}


class StudentSkill(db.Model):
    __tablename__ = "student_skills"
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    skill_id = db.Column(db.Integer, db.ForeignKey("skills.id", ondelete="CASCADE"), nullable=False)
    proficiency_level = db.Column(db.SmallInteger, nullable=False, default=1)
    # Where the skill came from: "resume", "manual" or "academic". Manual entries are never
    # overwritten by automatic extraction (integration rule).
    evidence_source = db.Column(db.String(20), nullable=False, default="manual")
    evidence_text = db.Column(db.String(300))
    updated_at = db.Column(db.DateTime(timezone=True), default=_now, onupdate=_now)

    skill = db.relationship("Skill")
    __table_args__ = (
        db.UniqueConstraint("student_id", "skill_id", name="uq_student_skill"),
        db.CheckConstraint("proficiency_level BETWEEN 1 AND 3", name="ck_student_skill_level"),
    )

    @property
    def level_label(self):
        return LEVELS.get(self.proficiency_level, "?")


class CareerProfile(db.Model):
    __tablename__ = "career_profiles"
    id = db.Column(db.Integer, primary_key=True)
    career_name = db.Column(db.String(80), nullable=False, unique=True)
    career_description = db.Column(db.Text, nullable=False)
    required_skills = db.Column(db.JSON, nullable=False)   # [{"skill", "weight" 1-3, "stage"}]
    stages = db.Column(db.JSON, nullable=False)            # stage names, in learning order
    related_subjects = db.Column(db.JSON, nullable=False, default=list)
    interests = db.Column(db.JSON, nullable=False, default=list)
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class Resume(db.Model):
    __tablename__ = "resumes"
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = db.Column(db.Integer, db.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, unique=True)
    extracted_data = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_now)
    document = db.relationship("Document")


class CareerRecommendation(db.Model):
    __tablename__ = "career_recommendations"
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    career_id = db.Column(db.Integer, db.ForeignKey("career_profiles.id", ondelete="CASCADE"), nullable=False)
    matching_score = db.Column(db.Float, nullable=False)
    explanation = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_now)
    career = db.relationship("CareerProfile")


class LearningRoadmap(db.Model):
    __tablename__ = "learning_roadmaps"
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    career_id = db.Column(db.Integer, db.ForeignKey("career_profiles.id", ondelete="CASCADE"), nullable=False)
    roadmap_data = db.Column(db.JSON, nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_now)
    career = db.relationship("CareerProfile")
    tasks = db.relationship("LearningProgress", cascade="all, delete-orphan", passive_deletes=True,
                            order_by="LearningProgress.position")

    @property
    def progress_pct(self):
        if not self.tasks:
            return 0
        return round(sum(1 for t in self.tasks if t.completion_status) * 100 / len(self.tasks))


class LearningProgress(db.Model):
    __tablename__ = "learning_progress"
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    roadmap_id = db.Column(db.Integer, db.ForeignKey("learning_roadmaps.id", ondelete="CASCADE"), nullable=False, index=True)
    position = db.Column(db.Integer, nullable=False)
    stage = db.Column(db.Integer, nullable=False)
    task_name = db.Column(db.String(255), nullable=False)
    skill_name = db.Column(db.String(80))
    completion_status = db.Column(db.Boolean, nullable=False, default=False)
    completed_at = db.Column(db.DateTime(timezone=True))
