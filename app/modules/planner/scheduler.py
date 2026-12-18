"""Rule-based study timetable (no AI needed, so it is free and works offline).

Rules (kept simple so a student can see why the plan looks the way it does):
1. The last 15% of days (at least 1 day when there are 3 or more) are for revision and practice tests.
2. Chapters are spread evenly over the study days.
3. Subjects take turns (round robin), so each day mixes subjects instead of one subject for a week.
4. Every 7th study day is a lighter catch-up day: finish anything left over, no new chapters.
5. Each day's time is split equally between that day's tasks.
"""
import math
from datetime import timedelta

MAX_ITEMS = 400


def interleave(items):
    """[(subject, topic, url)] -> same items, subjects taking turns, order inside a subject kept."""
    by_subject = {}
    for item in items:
        by_subject.setdefault(item[0], []).append(item)
    queues = list(by_subject.values())
    out = []
    while any(queues):
        for q in queues:
            if q:
                out.append(q.pop(0))
    return out


def build_schedule(items, start, exam, hours_per_day):
    """Return a list of task dicts: day, position, subject, title, kind, minutes, chapter_url."""
    items = interleave(items[:MAX_ITEMS])
    total_days = (exam - start).days  # the exam day itself is not a study day
    if total_days < 1 or not items:
        return []
    revision_days = max(1, round(total_days * 0.15)) if total_days >= 3 else 0
    study_dates = [start + timedelta(days=i) for i in range(total_days - revision_days)]
    catch_up = {d for i, d in enumerate(study_dates, start=1) if i % 7 == 0 and len(study_dates) > 7}
    new_days = [d for d in study_dates if d not in catch_up] or study_dates
    per_day = math.ceil(len(items) / len(new_days))
    minutes_total = int(hours_per_day * 60)

    tasks = []
    queue = list(items)
    for day in study_dates:
        if day in catch_up:
            tasks.append(dict(day=day, position=0, subject="All subjects", kind="revise", minutes=minutes_total,
                              title="Catch-up day: finish pending chapters and revise this week", chapter_url=None))
            continue
        todays = [queue.pop(0) for _ in range(min(per_day, len(queue)))]
        if not todays:
            tasks.append(dict(day=day, position=0, subject="All subjects", kind="practice", minutes=minutes_total,
                              title="Practice: solve questions from finished chapters", chapter_url=None))
            continue
        each = max(15, minutes_total // len(todays))
        for pos, (subject, topic, url) in enumerate(todays):
            tasks.append(dict(day=day, position=pos, subject=subject, title=f"Study: {topic}", kind="study",
                              minutes=each, chapter_url=url))

    subjects = list(dict.fromkeys(i[0] for i in items))
    revision_dates = [start + timedelta(days=i) for i in range(total_days - revision_days, total_days)]
    for n, day in enumerate(revision_dates):
        last_day = n == len(revision_dates) - 1
        if last_day and len(revision_dates) > 1:
            tasks.append(dict(day=day, position=0, subject="All subjects", kind="revise", minutes=minutes_total,
                              title="Light revision of key points and formulas. Sleep early!", chapter_url=None))
            continue
        # Each revision day covers the next few subjects in turn, plus one practice test.
        k = max(1, math.ceil(len(subjects) / max(1, len(revision_dates) - (1 if len(revision_dates) > 1 else 0))))
        todays = [subjects[(n * k + j) % len(subjects)] for j in range(min(k, len(subjects)))]
        each = max(15, minutes_total // (len(todays) + 1))
        for pos, subject in enumerate(todays):
            tasks.append(dict(day=day, position=pos, subject=subject, kind="revise", minutes=each,
                              title=f"Revise {subject}: notes, mind maps, important questions", chapter_url=None))
        tasks.append(dict(day=day, position=len(todays), subject=", ".join(todays)[:120], kind="practice",
                          minutes=each, title="Practice test: MCQs and past questions", chapter_url=None))
    return tasks


def parse_extra_topics(text):
    """'Physics: Optics' lines -> [(subject, topic, None)]. Lines without ':' go under 'Other'."""
    out = []
    for line in (text or "").splitlines():
        line = " ".join(line.split())[:240]
        if not line:
            continue
        if ":" in line:
            subject, topic = (p.strip() for p in line.split(":", 1))
            out.append(((subject or "Other")[:120], topic or subject, None))
        else:
            out.append(("Other", line, None))
    return out[:MAX_ITEMS]
