"""Centralized intelligence engine.

It reads ONE student's data from all three modules (documents, academics, skills/careers)
and combines it into:
  * a snapshot   – one place with everything known about the student
  * suggestions  – cross-module, explainable next steps, sorted by priority
  * a report     – the integrated student development report

Everything here is rule based and transparent: each suggestion says which data it used
and why it was made. Every query is filtered by student_id, so one student's data is
never mixed with another's.
"""
from datetime import datetime, timedelta, timezone

from ..models import (AIAnalysisHistory, Document, LearningProgress, LearningRoadmap,
                      Resume)
from ..modules.careermap.catalog import resources
from ..modules.careermap.matching import recommend, skill_gap, student_skills
from ..modules.edupredict.analytics import MIN_ATTENDANCE, analyse
from ..modules.edupredict.predictor import get_predictor
from .profile_service import get_or_create_profile, missing_profile_fields, profile_completeness

SOURCE_LABELS = {"documents": "DocuMind", "academics": "EduPredict", "career": "CareerMap", "profile": "Profile"}


def _documents(student_id):
    docs = Document.query.filter_by(student_id=student_id).order_by(Document.upload_date.desc()).all()
    study = [d for d in docs if d.category != "resume"]
    return {"all": docs, "study": study, "ready": [d for d in study if d.processing_status == "ready"]}


def _doc_mentions(doc, term):
    term = term.lower()
    hay = " ".join([doc.subject or "", doc.original_name] + [k["term"] for k in (doc.keywords or [])[:25]]).lower()
    return term in hay


def _activity(student_id, days=7):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = AIAnalysisHistory.query.filter(AIAnalysisHistory.student_id == student_id,
                                          AIAnalysisHistory.created_at >= since).all()
    counts = {}
    for r in rows:
        counts[r.analysis_type] = counts.get(r.analysis_type, 0) + 1
    tasks_done = LearningProgress.query.filter(LearningProgress.student_id == student_id,
                                               LearningProgress.completed_at >= since).count()
    return {"days": days, "analyses": len(rows), "by_type": counts, "tasks_done": tasks_done}


def snapshot(student, save_careers=False):
    """Everything EduPath AI knows about one student, gathered from all modules."""
    sid = student.id
    profile = get_or_create_profile(student)
    academics = analyse(sid, get_predictor())
    skills = student_skills(sid)
    docs = _documents(sid)
    resume = Resume.query.filter_by(student_id=sid).order_by(Resume.created_at.desc()).first()

    # Recomputed each time (9 careers, fast) so it always reflects the latest skills and marks.
    # save=True also stores the result in career_recommendations (used by the report history).
    careers = recommend(student, resume.extracted_data if resume else None, save=save_careers)
    top = careers[0] if careers and careers[0]["score"] > 0 else None
    gap = skill_gap(sid, top["career"]) if top else None

    roadmaps = (LearningRoadmap.query.filter_by(student_id=sid, is_active=True)
                .order_by(LearningRoadmap.created_at.desc()).all())
    return {
        "student": student, "profile": profile,
        "completeness": profile_completeness(profile), "missing_profile": missing_profile_fields(profile),
        "academics": academics, "skills": skills, "documents": docs, "resume": resume,
        "careers": careers, "top_career": top, "gap": gap, "roadmaps": roadmaps,
        "activity": _activity(sid),
    }


def _add(out, priority, title, why, sources, action=None, link=None, icon="lightbulb"):
    out.append({"priority": priority, "title": title, "why": why, "sources": [SOURCE_LABELS[s] for s in sources],
                "action": action, "link": link, "icon": icon})


def suggestions(snap, url_for, limit=8):
    """Combine signals from all modules into explainable next steps.

    Priority (higher = more urgent) comes from simple rules, listed here so it is easy to check:
      100 weak or at-risk subject that the top career also needs (academics + career)
       90 weak or at-risk subject, with your own notes to revise from (academics + documents)
       80 weak or at-risk subject without notes (academics)
       70 low attendance (academics)
       60 missing key skill for the top career that your notes already cover (career + documents)
       50 next unfinished roadmap task (career)
       40 missing key skill for the top career (career)
       30 a missing input (no marks, no skills, no notes, profile incomplete)
    """
    out = []
    acad, gap, top = snap["academics"], snap["gap"], snap["top_career"]
    ready_docs = snap["documents"]["ready"]
    career_name = top["career"].career_name if top else None
    related_keys = [k.lower() for k in top["career"].related_subjects] if top else []

    for r in acad["weak"][:4]:
        name = r.subject.subject_name
        reason = f"{name}: {r.pct:.0f}% so far" if r.pct is not None else f"{name}: no marks yet"
        if r.prediction and r.prediction["at_risk"]:
            reason += (f"; the ML model (experimental) estimates a {r.prediction['risk_probability'] * 100:.0f}% "
                       "risk of finishing below 50%")
        notes = [d for d in ready_docs if _doc_mentions(d, name) or (d.subject and d.subject.lower() in name.lower())]
        if top and any(k in name.lower() for k in related_keys):
            _add(out, 100, f"Improve {name}: it matters for {career_name}",
                 reason + f". {career_name} is your best career match and uses this subject.",
                 ["academics", "career"] + (["documents"] if notes else []),
                 action="Make a practice quiz from your notes" if notes else "Upload your notes for this subject",
                 link=url_for("documind.detail", document_id=notes[0].id) if notes else url_for("documind.index"),
                 icon="exclamation-triangle")
        elif notes:
            _add(out, 90, f"Revise {name} from your notes", reason + f'. Your document "{notes[0].original_name}" covers it.',
                 ["academics", "documents"], action="Open the document and take a quiz",
                 link=url_for("documind.detail", document_id=notes[0].id), icon="journal-check")
        else:
            _add(out, 80, f"Give extra time to {name}", reason + ". No notes for it are uploaded yet.",
                 ["academics"], action="Upload notes so EduPath AI can make quizzes",
                 link=url_for("documind.index"), icon="journal-x")

    for r in acad["results"]:
        if r.attendance is not None and r.attendance < MIN_ATTENDANCE:
            _add(out, 70, f"Raise attendance in {r.subject.subject_name}",
                 f"Attendance is {r.attendance:.0f}%; many universities require {MIN_ATTENDANCE}% to sit the exam.",
                 ["academics"], link=url_for("edupredict.index"), icon="calendar-x")

    if gap:
        res = resources()
        for item in [i for i in gap["missing"] if i["weight"] >= 2][:3]:
            skill = item["skill"]
            notes = [d for d in ready_docs if _doc_mentions(d, skill)]
            if notes:
                _add(out, 60, f"Learn {skill} from your own notes",
                     f'{skill} is a {item["priority"].lower()}-priority skill for {career_name}, and your document '
                     f'"{notes[0].original_name}" mentions it.', ["career", "documents"],
                     action="Ask your documents about it", link=url_for("documind.ask"), icon="book")
            else:
                r = res.get(skill)
                _add(out, 40, f"Learn {skill}",
                     f'{skill} is a {item["priority"].lower()}-priority skill for {career_name} and is not in your skills yet.',
                     ["career"], action=r[0] if r else "See the skill gap",
                     link=r[1] if r else url_for("careermap.career", career_id=top["career"].id), icon="tools")

    for rm in snap["roadmaps"][:2]:
        nxt = next((t for t in rm.tasks if not t.completion_status), None)
        if nxt:
            _add(out, 50, f"Next on your {rm.career.career_name} roadmap: {nxt.task_name}",
                 f"You have finished {rm.progress_pct}% of this roadmap.", ["career"],
                 action="Open roadmap", link=url_for("careermap.roadmap", roadmap_id=rm.id), icon="signpost-split")

    if not acad["results"]:
        _add(out, 30, "Add your subject marks", "Academic analysis and predictions need your marks.",
             ["academics"], action="Add marks", link=url_for("edupredict.records"), icon="journal-plus")
    if not snap["skills"]:
        _add(out, 30, "Upload your resume or add skills", "Career matching needs your skills.",
             ["career"], action="Add skills", link=url_for("careermap.resume"), icon="file-earmark-person")
    if not snap["documents"]["study"]:
        _add(out, 30, "Upload your study notes", "Summaries, quizzes and answers are made from your own notes.",
             ["documents"], action="Upload notes", link=url_for("documind.index"), icon="cloud-upload")
    if snap["missing_profile"]:
        _add(out, 30, "Complete your profile", "Missing: " + ", ".join(snap["missing_profile"]) + ".",
             ["profile"], action="Edit profile", link=url_for("profile.edit"), icon="person-circle")

    out.sort(key=lambda s: -s["priority"])
    return out[:limit]


def report(snap, url_for):
    """Integrated student development report (plain data, rendered by a template and saved to history)."""
    acad = snap["academics"]
    top3 = [c for c in snap["careers"][:3] if c["score"] > 0]
    strengths = [f"{r.subject.subject_name} ({r.pct:.0f}%)" for r in acad["strong"][:5]]
    strengths += [f"{name} ({s.level_label})" for name, s in snap["skills"].items() if s.proficiency_level == 3][:5]
    weaknesses = [f"{r.subject.subject_name} ({r.pct:.0f}%)" for r in acad["weak"][:5] if r.pct is not None]
    if snap["gap"]:
        weaknesses += [f'{i["skill"]} (missing, {i["priority"].lower()} priority)' for i in snap["gap"]["missing"]
                       if i["weight"] >= 3][:5]
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC"),
        "academic": {"cgpa": acad["cgpa"], "overall_pct": acad["overall_pct"], "credits": acad["credits_completed"],
                     "semesters": acad["semesters"], "trend": acad["trend"], "subjects": len(acad["results"])},
        "strengths": strengths, "weaknesses": weaknesses,
        "skills": sorted(snap["skills"]), "documents": len(snap["documents"]["study"]),
        "careers": [{"name": c["career"].career_name, "score": c["score"],
                     "reasons": c["explanation"].get("reasons", [])[:3]} for c in top3],
        "gap": {"coverage": snap["gap"]["coverage"], "missing": [i["skill"] for i in snap["gap"]["missing"]][:8]}
               if snap["gap"] else None,
        "roadmaps": [{"career": r.career.career_name, "progress": r.progress_pct} for r in snap["roadmaps"]],
        "activity": snap["activity"],
        "suggestions": [{k: s[k] for k in ("title", "why", "sources")} for s in suggestions(snap, url_for)],
    }
