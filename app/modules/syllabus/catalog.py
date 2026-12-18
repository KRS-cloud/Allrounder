"""Read-only syllabus data from data/tracks.json.

A "track" is one class of one board (e.g. CBSE Class 10) or one degree course (e.g. B.Com).
Each track has subjects, each subject has an ordered list of chapters (or units)."""
import json
import os
import re
from functools import lru_cache

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "tracks.json")

BOARDS = ["CBSE", "ICSE", "State Board"]
STREAMS = ["Science", "Commerce", "Arts"]


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


@lru_cache(maxsize=1)
def _data():
    with open(DATA_FILE, encoding="utf-8") as fh:
        data = json.load(fh)
    for track in data["tracks"]:
        for subject in track["subjects"]:
            subject["slug"] = slugify(subject["name"])
    return data


def note():
    return _data()["note"]


def all_tracks():
    return _data()["tracks"]


def school_tracks():
    return [t for t in all_tracks() if t["level"] == "school"]


def college_tracks():
    return [t for t in all_tracks() if t["level"] == "college"]


def get_track(track_id):
    return next((t for t in all_tracks() if t["id"] == track_id), None)


def get_subject(track, slug):
    return next((s for s in track["subjects"] if s["slug"] == slug), None) if track else None


def track_choices():
    """For a <select>: [(id, name)] grouped school first, then college."""
    return [(t["id"], t["name"]) for t in school_tracks()] + [(t["id"], t["name"]) for t in college_tracks()]


def chapter_key(track, subject, number):
    return f"{track['id']}/{subject['slug']}/{number}"


def suggest_track(profile):
    """Best syllabus for a student's profile, or None.
    School: their class (ICSE and State Board students get the NCERT-pattern track, the closest match).
    College: their chosen track, else a guess from the degree and branch text."""
    if profile is None:
        return None
    if profile.syllabus_track and get_track(profile.syllabus_track):
        return get_track(profile.syllabus_track)
    if profile.education_level == "school" and profile.class_level:
        return get_track(f"cbse-{profile.class_level}")
    degree = f"{profile.degree or ''} {profile.branch or ''}".lower()
    if not degree.strip():
        return None
    rules = [("mba", "mba"), ("bca", "bca"), ("b.com", "bcom"), ("bcom", "bcom"), ("commerce", "bcom"),
             ("mech", "btech-mech"), ("civil", "btech-civil"), ("electr", "btech-ece"), ("ece", "btech-ece"),
             ("b.tech", "btech-cse"), ("btech", "btech-cse"), ("b.e", "btech-cse"), ("engineering", "btech-cse"),
             ("bio", "bsc-bio"), ("zoology", "bsc-bio"), ("botany", "bsc-bio"), ("b.sc", "bsc-pcm"),
             ("bsc", "bsc-pcm"), ("science", "bsc-pcm"), ("b.a", "ba"), ("arts", "ba")]
    for word, track_id in rules:
        if word in degree:
            return get_track(track_id)
    return None


def subjects_for(track, profile=None):
    """Subjects of a track; for Class 11-12 the student's stream subjects come first."""
    subjects = list(track["subjects"])
    stream = profile.stream if profile is not None else None
    if stream:
        subjects.sort(key=lambda s: 0 if s.get("stream") in (None, stream) else 1)
    return subjects
