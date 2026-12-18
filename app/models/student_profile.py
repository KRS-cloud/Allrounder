from datetime import datetime, timezone

from ..extensions import db


class StudentProfile(db.Model):
    """The one central student profile shared by all three modules."""
    __tablename__ = "student_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"),
                        nullable=False, unique=True, index=True)
    college = db.Column(db.String(200))
    degree = db.Column(db.String(100))
    branch = db.Column(db.String(100))
    current_semester = db.Column(db.SmallInteger)
    graduation_year = db.Column(db.SmallInteger)
    interests = db.Column(db.Text)  # comma-separated for now
    # All-in-one learning: who is studying what. "school" (Class 1-12) or "college" (degree courses).
    education_level = db.Column(db.String(20))
    board = db.Column(db.String(60))          # CBSE / ICSE / State board (school students)
    class_level = db.Column(db.SmallInteger)  # 1-12 (school students)
    stream = db.Column(db.String(30))         # Science / Commerce / Arts (Class 11-12)
    syllabus_track = db.Column(db.String(60)) # id of the syllabus the student follows (see modules/syllabus)
    updated_at = db.Column(db.DateTime(timezone=True),
                           default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    user = db.relationship("User", back_populates="profile")

    __table_args__ = (
        db.CheckConstraint("current_semester IS NULL OR current_semester BETWEEN 1 AND 12",
                           name="ck_profile_semester"),
        db.CheckConstraint("graduation_year IS NULL OR graduation_year BETWEEN 1990 AND 2100",
                           name="ck_profile_grad_year"),
        db.CheckConstraint("class_level IS NULL OR class_level BETWEEN 1 AND 12", name="ck_profile_class"),
    )

    # Fields that count towards "profile complete". School and college students need different ones.
    COMPLETENESS_FIELDS = ("college", "degree", "branch", "current_semester",
                           "graduation_year", "interests")
    SCHOOL_COMPLETENESS_FIELDS = ("college", "board", "class_level", "syllabus_track", "interests")

    @property
    def is_school(self):
        return self.education_level == "school"

    @property
    def completeness_fields(self):
        return self.SCHOOL_COMPLETENESS_FIELDS if self.is_school else self.COMPLETENESS_FIELDS

    @property
    def level_label(self):
        """Short text such as "CBSE Class 10" or "B.Tech CSE, Sem 5"."""
        if self.is_school:
            parts = [self.board or "", f"Class {self.class_level}" if self.class_level else ""]
            if self.stream and (self.class_level or 0) >= 11:
                parts.append(f"({self.stream})")
            return " ".join(p for p in parts if p) or "School student"
        parts = [p for p in (self.degree, self.branch) if p]
        text = " ".join(parts)
        if self.current_semester:
            text += f", Sem {self.current_semester}"
        return text or "College student"

    @property
    def interest_list(self):
        if not self.interests:
            return []
        return [i.strip() for i in self.interests.split(",") if i.strip()]
