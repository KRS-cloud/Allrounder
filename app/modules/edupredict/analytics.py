"""Academic performance analysis: percentages, grade points, SGPA/CGPA, strengths,
weaknesses, trends and explainable recommendations.

Grade-point scale: a common Indian 10-point scale (UGC-style). Universities differ,
so the scale is defined in one place (GRADE_SCALE) and shown to the student."""
from dataclasses import dataclass, field

from ...models import Document, Subject

GRADE_SCALE = [  # (minimum %, grade, points)
    (90, "O", 10), (80, "A+", 9), (70, "A", 8), (60, "B+", 7), (50, "B", 6), (45, "C", 5), (40, "P", 4), (0, "F", 0),
]
STRONG_PCT = 75
WEAK_PCT = 50
MIN_ATTENDANCE = 75


def grade_for(pct):
    for minimum, grade, points in GRADE_SCALE:
        if pct >= minimum:
            return grade, points
    return "F", 0


@dataclass
class SubjectResult:
    subject: Subject
    pct: float | None
    internal_pct: float | None
    complete: bool           # external marks entered
    grade: str | None = None
    points: int | None = None
    attendance: float | None = None
    prediction: dict | None = None
    flags: list = field(default_factory=list)


def subject_result(subject):
    r = subject.record
    if r is None:
        return SubjectResult(subject, None, None, False)
    internal_pct = r.internal_marks / r.internal_max * 100 if r.internal_marks is not None and r.internal_max else None
    parts = [(r.internal_marks, r.internal_max), (r.external_marks, r.external_max),
             (r.assignment_marks, r.assignment_max)]
    got = [(m, mx) for m, mx in parts if m is not None and mx]
    pct = sum(m for m, _ in got) / sum(mx for _, mx in got) * 100 if got else None
    complete = r.external_marks is not None
    res = SubjectResult(subject, round(pct, 1) if pct is not None else None,
                        round(internal_pct, 1) if internal_pct is not None else None, complete,
                        attendance=r.attendance)
    if complete and pct is not None:
        res.grade, res.points = grade_for(pct)
    if r.attendance is not None and r.attendance < MIN_ATTENDANCE:
        res.flags.append(f"Attendance {r.attendance:.0f}% is below {MIN_ATTENDANCE}%")
    return res


def analyse(student_id, predictor=None):
    subjects = (Subject.query.filter_by(student_id=student_id)
                .order_by(Subject.semester, Subject.subject_name).all())
    results = [subject_result(s) for s in subjects]

    semesters = {}
    for res in results:
        semesters.setdefault(res.subject.semester, []).append(res)
    sem_summary = []
    for sem in sorted(semesters):
        done = [r for r in semesters[sem] if r.complete and r.points is not None]
        credits = sum(r.subject.credits for r in done)
        sgpa = round(sum(r.points * r.subject.credits for r in done) / credits, 2) if credits else None
        pcts = [r.pct for r in semesters[sem] if r.pct is not None]
        sem_summary.append({"semester": sem, "sgpa": sgpa, "subjects": len(semesters[sem]),
                            "completed": len(done), "avg_pct": round(sum(pcts) / len(pcts), 1) if pcts else None})

    done_all = [r for r in results if r.complete and r.points is not None]
    total_credits = sum(r.subject.credits for r in done_all)
    cgpa = round(sum(r.points * r.subject.credits for r in done_all) / total_credits, 2) if total_credits else None
    pcts = [r.pct for r in done_all]
    overall_pct = round(sum(pcts) / len(pcts), 1) if pcts else None

    # Past failures = completed subjects below the pass mark, used by the ML model.
    past_failures = sum(1 for r in done_all if r.points == 0)
    if predictor is not None:
        for r in results:
            if not r.complete and r.internal_pct is not None:
                r.prediction = predictor.predict(r.internal_pct, past_failures)

    scored = [r for r in results if r.pct is not None]
    strong = sorted([r for r in scored if r.pct >= STRONG_PCT], key=lambda r: -r.pct)
    weak = sorted([r for r in scored if r.pct < WEAK_PCT or (r.prediction and r.prediction["at_risk"])],
                  key=lambda r: r.pct)

    trend = None
    sgpas = [s for s in sem_summary if s["sgpa"] is not None]
    if len(sgpas) >= 2:
        diff = round(sgpas[-1]["sgpa"] - sgpas[-2]["sgpa"], 2)
        trend = {"from": sgpas[-2]["semester"], "to": sgpas[-1]["semester"], "change": diff}

    return {"results": results, "semesters": sem_summary, "cgpa": cgpa, "overall_pct": overall_pct,
            "credits_completed": total_credits, "strong": strong, "weak": weak, "trend": trend,
            "past_failures": past_failures,
            "recommendations": recommendations(student_id, results, weak)}


def _matching_documents(student_id, subject_name):
    name = subject_name.lower()
    docs = Document.query.filter_by(student_id=student_id, processing_status="ready").all()
    matches = []
    for d in docs:
        hay = " ".join([d.subject or "", d.original_name] + [k["term"] for k in (d.keywords or [])[:10]]).lower()
        if name in hay or (d.subject and d.subject.lower() in name):
            matches.append(d)
    return matches[:3]


def recommendations(student_id, results, weak, weekly_hours=12):
    """Explainable, rule-based advice. Each item says WHY it was suggested."""
    recs = []
    # Need score: how far below 100% a subject is, weighted by credits; at-risk subjects get a boost.
    need = []
    for r in results:
        if r.pct is None:
            continue
        score = (100 - r.pct) * r.subject.credits
        if r.prediction and r.prediction["at_risk"]:
            score *= 1.5
        if r.attendance is not None and r.attendance < MIN_ATTENDANCE:
            score *= 1.2
        if not r.complete:  # only current subjects can still be improved
            need.append((score, r))
    need.sort(key=lambda x: -x[0])
    total = sum(s for s, _ in need) or 1
    plan = [{"subject": r.subject.subject_name, "hours": max(1, round(weekly_hours * s / total)),
             "why": f"{r.pct:.0f}% so far" + (", predicted at risk" if r.prediction and r.prediction["at_risk"] else "")
                    + (f", attendance {r.attendance:.0f}%" if r.attendance is not None and r.attendance < MIN_ATTENDANCE else "")}
            for s, r in need[:5]]

    for r in weak[:5]:
        docs = _matching_documents(student_id, r.subject.subject_name)
        reason = f"Your score is {r.pct:.0f}%" if r.pct is not None else "No marks yet"
        if r.prediction and r.prediction["at_risk"]:
            reason += f"; the model estimates a {r.prediction['risk_probability']*100:.0f}% risk of finishing below 50%"
        recs.append({"title": f"Give extra time to {r.subject.subject_name}", "why": reason,
                     "documents": [{"id": d.id, "name": d.original_name} for d in docs],
                     "action": "Revise its weakest units, practise past questions and generate a DocuMind quiz."})
    for r in results:
        if r.attendance is not None and r.attendance < MIN_ATTENDANCE:
            recs.append({"title": f"Improve attendance in {r.subject.subject_name}",
                         "why": f"Attendance is {r.attendance:.0f}%. Many universities require {MIN_ATTENDANCE}% to sit the exam.",
                         "documents": [], "action": "Attend every remaining class and speak to the teacher if needed."})
    return {"items": recs[:8], "weekly_plan": plan, "weekly_hours": weekly_hours}
