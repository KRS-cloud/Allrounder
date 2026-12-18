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
    updated_at = db.Column(db.DateTime(timezone=True),
                           default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    user = db.relationship("User", back_populates="profile")

    __table_args__ = (
        db.CheckConstraint("current_semester IS NULL OR current_semester BETWEEN 1 AND 12",
                           name="ck_profile_semester"),
        db.CheckConstraint("graduation_year IS NULL OR graduation_year BETWEEN 1990 AND 2100",
                           name="ck_profile_grad_year"),
    )

    COMPLETENESS_FIELDS = ("college", "degree", "branch", "current_semester",
                           "graduation_year", "interests")

    @property
    def interest_list(self):
        if not self.interests:
            return []
        return [i.strip() for i in self.interests.split(",") if i.strip()]
