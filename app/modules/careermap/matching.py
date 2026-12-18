"""Career matching, skill gaps and roadmaps – transparent, weighted and explainable.

Matching score (0-100) = weighted average of up to four parts:
  Skills    60%  required skills you have, weighted by importance and by your level
  Academics 20%  your marks in subjects related to the career (from EduPredict)
  Interests 10%  overlap between your profile interests and the career
  Profile text similarity 10%  TF-IDF similarity of your skills/projects to the career description
If a part has no data (e.g. no marks yet), it is left out and the others are re-weighted.
A high score means "your profile looks similar to what this career needs", NOT "you are qualified".
"""
import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ...extensions import db
from ...models import CareerProfile, CareerRecommendation, LearningProgress, LearningRoadmap, StudentSkill, Subject
from ..edupredict.analytics import subject_result
from .catalog import ensure_seeded, resources

WEIGHTS = {"skills": 0.6, "academics": 0.2, "interests": 0.1, "similarity": 0.1}
LEVEL_FACTOR = {1: 0.6, 2: 0.85, 3: 1.0}
PRIORITY = {3: "High", 2: "Medium", 1: "Low"}


def student_skills(student_id):
    rows = StudentSkill.query.filter_by(student_id=student_id).all()
    return {r.skill.skill_name: r for r in rows}


def _related_subjects(student_id, career):
    out = []
    for s in Subject.query.filter_by(student_id=student_id).all():
        name = s.subject_name.lower()
        if any(k in name for k in career.related_subjects):
            res = subject_result(s)
            if res.pct is not None:
                out.append((s.subject_name, res.pct))
    return out


def _interest_overlap(profile, career):
    interests = [i.lower() for i in (profile.interest_list if profile else [])]
    hits = [i for i in interests if any(k in i or i in k for k in career.interests)]
    return hits, interests


def _profile_text(skills, profile, resume_data):
    parts = [" ".join(skills)]
    if profile:
        parts.append(" ".join(profile.interest_list))
    if resume_data:
        parts += resume_data.get("projects", []) + resume_data.get("experience", [])
    return " ".join(parts)


def score_career(career, skills, related, interest_hits, interests, similarity):
    total_w = sum(r["weight"] for r in career.required_skills)
    have = []
    got = 0.0
    for req in career.required_skills:
        s = skills.get(req["skill"])
        if s:
            got += req["weight"] * LEVEL_FACTOR[s.proficiency_level]
            have.append(req["skill"])
    parts = {"skills": got / total_w if total_w else 0}
    if related:
        parts["academics"] = min(1.0, sum(p for _, p in related) / len(related) / 100)
    if interests:
        parts["interests"] = min(1.0, len(interest_hits) / max(1, min(len(interests), 3)))
    if similarity is not None:
        parts["similarity"] = similarity
    weight_sum = sum(WEIGHTS[k] for k in parts)
    score = sum(parts[k] * WEIGHTS[k] for k in parts) / weight_sum * 100
    missing_high = [r["skill"] for r in career.required_skills if r["weight"] == 3 and r["skill"] not in skills]
    reasons = []
    if have:
        reasons.append(f"You have {len(have)} of {len(career.required_skills)} required skills: {', '.join(have[:6])}"
                       + ("…" if len(have) > 6 else ""))
    if related:
        reasons.append("Related subjects: " + ", ".join(f"{n} ({p:.0f}%)" for n, p in related[:4]))
    if interest_hits:
        reasons.append("Matches your interests: " + ", ".join(interest_hits))
    if missing_high:
        reasons.append("Key skills still missing: " + ", ".join(missing_high[:5]))
    return round(score, 1), {"parts": {k: round(v * 100) for k, v in parts.items()},
                             "weights": {k: WEIGHTS[k] for k in parts}, "reasons": reasons,
                             "have": have, "missing_high": missing_high}


def recommend(student, resume_data=None, save=True):
    ensure_seeded()
    careers = CareerProfile.query.filter_by(is_active=True).order_by(CareerProfile.career_name).all()
    skills = student_skills(student.id)
    profile = student.profile
    text = _profile_text(list(skills), profile, resume_data)
    similarities = {}
    if text.strip():
        docs = [c.career_description + " " + " ".join(r["skill"] for r in c.required_skills) for c in careers]
        vec = TfidfVectorizer(stop_words="english").fit(docs + [text])
        sims = cosine_similarity(vec.transform([text]), vec.transform(docs)).ravel()
        similarities = {c.id: float(s) for c, s in zip(careers, sims)}
    results = []
    for c in careers:
        related = _related_subjects(student.id, c)
        hits, interests = _interest_overlap(profile, c)
        score, explanation = score_career(c, skills, related, hits, interests, similarities.get(c.id))
        results.append({"career": c, "score": score, "explanation": explanation})
    results.sort(key=lambda r: -r["score"])
    if save:
        CareerRecommendation.query.filter_by(student_id=student.id).delete()
        for r in results:
            db.session.add(CareerRecommendation(student_id=student.id, career_id=r["career"].id,
                                                matching_score=r["score"], explanation=r["explanation"]))
        db.session.commit()
    return results


def skill_gap(student_id, career):
    skills = student_skills(student_id)
    existing, missing, weak = [], [], []
    for req in sorted(career.required_skills, key=lambda r: (r["stage"], -r["weight"])):
        item = {"skill": req["skill"], "weight": req["weight"], "priority": PRIORITY[req["weight"]],
                "stage": req["stage"], "stage_name": career.stages[req["stage"] - 1]}
        s = skills.get(req["skill"])
        if s is None:
            missing.append(item)
        else:
            item.update(level=s.proficiency_level, level_label=s.level_label, source=s.evidence_source)
            existing.append(item)
            if s.proficiency_level == 1 and req["weight"] >= 2:
                weak.append(item)
    order = sorted(missing + weak, key=lambda i: (i["stage"], -i["weight"]))
    coverage = round(len(existing) * 100 / len(career.required_skills)) if career.required_skills else 0
    return {"existing": existing, "missing": missing, "weak": weak, "learning_order": order, "coverage": coverage}


def build_roadmap(student, career, academic_notes=None):
    """Create a personalised roadmap: known skills are marked as done (or 'revise' if Beginner),
    missing skills become tasks in stage order, weak related subjects are added to stage 1."""
    gap = skill_gap(student.id, career)
    by_stage = {i + 1: {"name": n, "tasks": []} for i, n in enumerate(career.stages)}
    known = {i["skill"]: i for i in gap["existing"]}
    for req in sorted(career.required_skills, key=lambda r: (r["stage"], -r["weight"])):
        name = req["skill"]
        res = resources().get(name)
        k = known.get(name)
        if k and k["level"] >= 2:
            by_stage[req["stage"]]["tasks"].append({"task": f"{name}: already known ({k['level_label']}) – keep practising",
                                                    "skill": name, "done": True, "priority": PRIORITY[req["weight"]]})
            continue
        verb = "Strengthen" if k else "Learn"
        task = {"task": f"{verb} {name}", "skill": name, "done": False, "priority": PRIORITY[req["weight"]]}
        if res:
            task["resource"] = {"title": res[0], "url": res[1]}
        by_stage[req["stage"]]["tasks"].append(task)
    for note in academic_notes or []:
        by_stage[1]["tasks"].insert(0, {"task": note, "skill": None, "done": False, "priority": "High"})
    by_stage[len(by_stage)]["tasks"] += [
        {"task": f"Build a portfolio project for {career.career_name}", "skill": None, "done": False, "priority": "High"},
        {"task": "Update your resume and re-upload it here", "skill": None, "done": False, "priority": "Medium"},
    ]
    data = {"career": career.career_name, "coverage_at_start": gap["coverage"],
            "stages": [by_stage[i] for i in sorted(by_stage)]}

    LearningRoadmap.query.filter_by(student_id=student.id, career_id=career.id, is_active=True).update({"is_active": False})
    roadmap = LearningRoadmap(student_id=student.id, career_id=career.id, roadmap_data=data)
    db.session.add(roadmap)
    db.session.flush()
    pos = 0
    for stage_no, stage in enumerate(data["stages"], start=1):
        for t in stage["tasks"]:
            db.session.add(LearningProgress(student_id=student.id, roadmap_id=roadmap.id, position=pos, stage=stage_no,
                                            task_name=t["task"][:255], skill_name=t["skill"],
                                            completion_status=t["done"]))
            pos += 1
    db.session.commit()
    return roadmap


def academic_notes_for(student_id, career):
    notes = []
    for name, pct in _related_subjects(student_id, career):
        if pct < 60:
            notes.append(f"Revise {name} – you scored {pct:.0f}% and it matters for this career")
    return notes


def apply_resume_skills(student_id, parsed):
    """Add skills found in a resume. Never lowers or overwrites skills the student set by hand."""
    from ...models import Skill
    added, updated = [], []
    current = student_skills(student_id)
    for name, info in parsed.get("skills", {}).items():
        existing = current.get(name)
        if existing is None:
            skill = Skill.query.filter_by(skill_name=name).first()
            if skill:
                db.session.add(StudentSkill(student_id=student_id, skill_id=skill.id, proficiency_level=info["level"],
                                            evidence_source="resume", evidence_text=info["evidence"][:300]))
                added.append(name)
        elif existing.evidence_source == "resume" and info["level"] > existing.proficiency_level:
            existing.proficiency_level = info["level"]
            existing.evidence_text = info["evidence"][:300]
            updated.append(name)
    db.session.commit()
    return added, updated


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
