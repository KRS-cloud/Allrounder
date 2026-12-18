"""Account privacy tools: export all of a student's data, and delete the account with all its files."""
import json
import os
import shutil
from datetime import datetime, timezone

from flask import current_app

from ..extensions import db
from ..models import (AIAnalysisHistory, Document, LearningRoadmap, Resume, StudentSkill, StudyPlan, Subject)


def _iso(dt):
    return dt.isoformat() if dt else None


def export_data(user):
    """Everything stored about this user, as JSON. Uploaded files themselves are not included
    (the student can download each one from DocuMind); their metadata is."""
    sid = user.id
    p = user.profile
    data = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "account": {"name": user.name, "email": user.email, "role": user.role, "created_at": _iso(user.created_at)},
        "profile": {k: getattr(p, k) for k in ("college", "degree", "branch", "current_semester", "graduation_year",
                                              "interests", "education_level", "board", "class_level", "stream",
                                              "syllabus_track")} if p else None,
        "subjects": [{"name": s.subject_name, "code": s.subject_code, "semester": s.semester, "credits": s.credits,
                      "record": {k: getattr(s.record, k) for k in (
                          "internal_marks", "internal_max", "external_marks", "external_max", "assignment_marks",
                          "assignment_max", "attendance", "academic_year")} if s.record else None}
                     for s in Subject.query.filter_by(student_id=sid).all()],
        "documents": [{"name": d.original_name, "type": d.file_type, "size_bytes": d.file_size, "subject": d.subject,
                       "category": d.category, "uploaded": _iso(d.upload_date), "status": d.processing_status}
                      for d in Document.query.filter_by(student_id=sid).all()],
        "skills": [{"skill": s.skill.skill_name, "level": s.proficiency_level, "source": s.evidence_source}
                   for s in StudentSkill.query.filter_by(student_id=sid).all()],
        "resumes": [r.extracted_data for r in Resume.query.filter_by(student_id=sid).all()],
        "roadmaps": [{"career": r.career.career_name, "active": r.is_active, "created": _iso(r.created_at),
                      "tasks": [{"task": t.task_name, "done": t.completion_status} for t in r.tasks]}
                     for r in LearningRoadmap.query.filter_by(student_id=sid).all()],
        "study_plans": [{"title": pl.title, "start": _iso(pl.start_date), "exam": _iso(pl.exam_date),
                         "hours_per_day": pl.hours_per_day,
                         "tasks": [{"day": _iso(t.day), "subject": t.subject, "task": t.title, "done": t.done}
                                   for t in pl.tasks]}
                        for pl in StudyPlan.query.filter_by(student_id=sid).all()],
        "ai_history": [{"module": a.module_name, "type": a.analysis_type, "title": a.title, "method": a.method,
                        "created": _iso(a.created_at), "result": a.result}
                       for a in AIAnalysisHistory.query.filter_by(student_id=sid).all()],
    }
    return json.dumps(data, indent=2, ensure_ascii=False, default=str)


def delete_account(user):
    """Delete the user, every database row that belongs to them, and their files on disk."""
    sid = int(user.id)
    db.session.delete(user)  # database rows are removed by ON DELETE CASCADE / ORM cascades
    db.session.commit()
    for key in ("UPLOAD_FOLDER", "EMBEDDINGS_FOLDER"):
        base = os.path.abspath(current_app.config[key])
        folder = os.path.abspath(os.path.join(base, str(sid)))
        if folder.startswith(base + os.sep) and os.path.isdir(folder):
            shutil.rmtree(folder, ignore_errors=True)
