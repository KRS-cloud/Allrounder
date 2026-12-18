"""Shared student-profile logic. Modules read the profile through here
instead of touching each other's data directly."""
from ..extensions import db
from ..models import StudentProfile


def get_or_create_profile(user):
    if user.profile is None:
        user.profile = StudentProfile()
        db.session.commit()
    return user.profile


def profile_completeness(profile) -> int:
    """Percent of core profile fields that are filled in (0-100)."""
    if profile is None:
        return 0
    fields = profile.completeness_fields
    filled = sum(1 for f in fields if getattr(profile, f) not in (None, ""))
    return round(filled * 100 / len(fields))


def missing_profile_fields(profile):
    labels = {
        "college": "College", "degree": "Degree", "branch": "Branch",
        "current_semester": "Current semester", "graduation_year": "Graduation year",
        "interests": "Interests", "board": "Board", "class_level": "Class", "syllabus_track": "Syllabus",
    }
    if profile is None:
        return [labels[f] for f in StudentProfile.COMPLETENESS_FIELDS]
    return [labels[f] for f in profile.completeness_fields
            if getattr(profile, f) in (None, "")]
