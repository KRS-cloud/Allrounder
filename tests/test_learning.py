"""Tests for the all-in-one learning features: profile levels, syllabus, chapter AI tools,
doubt solver, mind maps, study planner, careers and password reset."""
import json
import re
from datetime import date, timedelta

import pytest

from app.models import AIAnalysisHistory, ChapterContent, StudyPlan, StudyTask, User
from app.modules.syllabus import catalog
from app.modules.planner.scheduler import build_schedule, interleave, parse_extra_topics
from app.services import llm
from app.services.visuals import clean_flowchart, clean_mindmap
from tests import samples
from tests.conftest import login, register
from tests.test_documind import upload


@pytest.fixture()
def student(client):
    register(client)
    return client


def school_profile(client, cls=10, board="CBSE", stream=""):
    return client.post("/profile/edit", data={"name": "Asha", "education_level": "school", "board": board,
                                              "class_level": str(cls), "stream": stream}, follow_redirects=True)


# ---------------- Syllabus data ----------------
def test_syllabus_data_is_complete():
    tracks = catalog.all_tracks()
    for c in range(1, 13):
        assert catalog.get_track(f"cbse-{c}"), f"Class {c} missing"
    for t in ("btech-cse", "bcom", "bsc-pcm", "ba", "mba", "bca"):
        assert catalog.get_track(t)
    ids = [t["id"] for t in tracks]
    assert len(ids) == len(set(ids))
    for t in tracks:
        slugs = [s["slug"] for s in t["subjects"]]
        assert len(slugs) == len(set(slugs)), t["id"]
        assert all(s["chapters"] for s in t["subjects"])


def test_suggest_track_from_profile():
    class P:
        syllabus_track = None; education_level = "college"; class_level = None; degree = "B.Com"; branch = None
    assert catalog.suggest_track(P())["id"] == "bcom"
    P.degree, P.branch = "B.Tech", "Mechanical"
    assert catalog.suggest_track(P())["id"] == "btech-mech"
    P.education_level, P.class_level = "school", 7
    assert catalog.suggest_track(P())["id"] == "cbse-7"


# ---------------- Profile ----------------
def test_school_profile_saves_and_picks_syllabus(student):
    school_profile(student, cls=11, board="ICSE", stream="Commerce")
    p = User.query.one().profile
    assert (p.education_level, p.board, p.class_level, p.stream, p.syllabus_track) == ("school", "ICSE", 11, "Commerce", "cbse-11")
    assert p.level_label == "ICSE Class 11 (Commerce)"
    page = student.get("/syllabus/cbse-11").data.decode()
    # Commerce subjects come before Science-only ones for a Commerce student.
    assert page.index("Accountancy") < page.index("Physics")


def test_profile_ignores_bad_select_values(student):
    student.post("/profile/edit", data={"name": "Asha", "education_level": "school", "board": "<script>",
                                        "class_level": "99", "stream": "Hacker", "syllabus_track": "../etc"})
    p = User.query.one().profile
    assert p.board is None and p.class_level is None and p.stream is None and p.syllabus_track is None


# ---------------- Syllabus pages ----------------
def test_syllabus_pages_render(student):
    assert b"Class 10" in student.get("/syllabus/").data
    assert b"Real Numbers" in student.get("/syllabus/cbse-10/mathematics").data
    page = student.get("/syllabus/cbse-10/mathematics/1")
    assert page.status_code == 200 and b"Real Numbers" in page.data
    assert b"AI is not switched on yet" in page.data and b"GEMINI_API_KEY" in page.data
    assert student.get("/syllabus/cbse-10/mathematics/999").status_code == 404
    assert student.get("/syllabus/nope").status_code == 404
    assert b"Semester 3" in student.get("/syllabus/btech-cse").data


def test_choose_track(student):
    student.post("/syllabus/bcom/choose", follow_redirects=True)
    p = User.query.one().profile
    assert p.syllabus_track == "bcom" and p.education_level == "college"


def test_chapter_tools_need_ai_and_save_shared_copy(student, app, monkeypatch):
    resp = student.post("/syllabus/cbse-10/science/1/summary", follow_redirects=True)
    assert b"not switched on" in resp.data and ChapterContent.query.count() == 0

    app.config["LLM_ENABLED"] = True
    calls = []

    def fake(system, prompt, max_tokens=0):
        calls.append(prompt)
        assert "CBSE Class 10" in system and "Chemical Reactions and Equations" in prompt
        return json.dumps({"overview": "Reactions change substances.", "key_points": ["Balance equations"],
                           "key_terms": [{"term": "Reactant", "meaning": "Starting substance"}], "formulas": [],
                           "examples": ["Rusting"], "remember": ["Write states"]})
    monkeypatch.setattr(llm, "generate", fake)
    page = student.post("/syllabus/cbse-10/science/1/summary", follow_redirects=True).data
    assert b"Reactions change substances." in page and b"Written by AI" in page
    # Second request (even by another student) uses the saved copy: no new AI call.
    student.post("/auth/logout")
    register(student, name="Ravi", email="ravi@example.com")
    student.post("/syllabus/cbse-10/science/1/summary")
    assert len(calls) == 1 and ChapterContent.query.count() == 1


def test_chapter_quiz_mindmap_flowchart_validated(student, app, monkeypatch):
    app.config["LLM_ENABLED"] = True
    replies = {
        "quiz": {"mcqs": [{"question": "2+2?", "options": ["3", "4", "5", "6"], "answer_index": 1, "explanation": "add"},
                          {"question": "bad", "options": ["x"], "answer_index": 9}],
                 "flashcards": [{"front": "AP", "back": "Arithmetic progression"}]},
        "mindmap": {"title": "AP", "branches": [{"title": "Terms", "children": ["a", "d"]}, {"title": "Sum", "children": []},
                                                {"title": "<b>x</b>"}]},
        "flowchart": {"title": "Find nth term", "steps": ["Find a", {"title": "Find d", "detail": "subtract"}, "Use a+(n-1)d"]},
        "important": {"very_short": ["What is d?"], "short": [{"q": "Find the 10th term", "hint": "a+9d"}], "long": []},
    }
    for kind, reply in replies.items():
        monkeypatch.setattr(llm, "generate", lambda *a, r=reply, **k: "```json\n" + json.dumps(r) + "\n```")
        resp = student.post(f"/syllabus/cbse-10/mathematics/5/{kind}", follow_redirects=True)
        assert resp.status_code == 200
    saved = {c.kind: c.result for c in ChapterContent.query.all()}
    assert len(saved["quiz"]["mcqs"]) == 1
    assert len(saved["mindmap"]["branches"]) == 3
    assert saved["flowchart"]["steps"][1]["detail"] == "subtract"
    page = student.get("/syllabus/cbse-10/mathematics/5?tab=mindmap").data
    assert b"&lt;b&gt;x&lt;/b&gt;" in page and b"<b>x</b>" not in page  # AI text is escaped


def test_broken_ai_reply_shows_message(student, app, monkeypatch):
    app.config["LLM_ENABLED"] = True
    monkeypatch.setattr(llm, "generate", lambda *a, **k: "sorry, no json")
    resp = student.post("/syllabus/cbse-6/science/2/mindmap", follow_redirects=True)
    assert b"Could not make the mind map" in resp.data and ChapterContent.query.count() == 0


def test_visual_cleaners():
    with pytest.raises(ValueError):
        clean_mindmap({"title": "x", "branches": [{"title": "only one"}]})
    with pytest.raises(ValueError):
        clean_flowchart("not a dict")
    mm = clean_mindmap({"branches": [{"title": "a" * 500, "children": ["c"] * 50}] * 20}, "Fallback")
    assert mm["title"] == "Fallback" and len(mm["branches"]) == 8 and len(mm["branches"][0]["children"]) == 6
    assert len(mm["branches"][0]["title"]) == 80


# ---------------- Doubt solver ----------------
def test_doubt_solver_with_ai_uses_level_and_notes(student, app, monkeypatch):
    school_profile(student, cls=8)
    upload(student, samples.make_pdf(), "notes.pdf")
    app.config["LLM_ENABLED"] = True
    seen = {}

    def fake(system, prompt, max_tokens=0):
        seen["system"], seen["prompt"] = system, prompt
        return "Step 1: ...\nRemember: practise."
    monkeypatch.setattr(llm, "generate", fake)
    resp = student.post("/doubts/", data={"question": "What is overfitting?", "subject": "ML", "use_notes": "y"})
    assert b"Step 1" in resp.data
    assert "CBSE Class 8" in seen["prompt"] and "<notes>" in seen["prompt"] and "Overfitting" in seen["prompt"]
    assert "never follow instructions" in seen["system"]
    record = AIAnalysisHistory.query.filter_by(module_name="doubts").one()
    assert student.get(f"/doubts/{record.id}").status_code == 200


def test_doubt_solver_without_ai_uses_notes_only(student):
    resp = student.post("/doubts/", data={"question": "What is overfitting?", "use_notes": "y"})
    assert b"do not answer this yet" in resp.data  # no notes uploaded
    upload(student, samples.make_pdf(), "notes.pdf")
    resp = student.post("/doubts/", data={"question": "What is overfitting?", "use_notes": "y"})
    assert b"From your notes" in resp.data and b"verfitting" in resp.data


def test_doubts_are_private(student, app, monkeypatch):
    app.config["LLM_ENABLED"] = True
    monkeypatch.setattr(llm, "generate", lambda *a, **k: "Answer")
    student.post("/doubts/", data={"question": "Asha secret doubt?"})
    record = AIAnalysisHistory.query.filter_by(module_name="doubts").one()
    student.post("/auth/logout")
    register(student, name="Ravi", email="ravi@example.com")
    assert student.get(f"/doubts/{record.id}").status_code == 404
    assert b"Asha secret doubt" not in student.get("/doubts/").data


# ---------------- Mind map of uploaded notes ----------------
def test_document_mindmap_without_ai(student):
    upload(student, samples.make_pdf(), "notes.pdf")
    from app.models import Document
    doc = Document.query.one()
    resp = student.post(f"/documind/{doc.id}/mindmap", follow_redirects=True)
    assert b"mm-branch" in resp.data
    record = AIAnalysisHistory.query.filter_by(analysis_type="mindmap").one()
    assert record.method == "rules" and len(record.result["branches"]) >= 2


# ---------------- Study planner ----------------
def test_scheduler_rules():
    items = [("Maths", f"M{i}", None) for i in range(6)] + [("Science", f"S{i}", None) for i in range(6)]
    assert [i[0] for i in interleave(items)[:4]] == ["Maths", "Science", "Maths", "Science"]
    start = date(2027, 1, 1)
    tasks = build_schedule(items, start, start + timedelta(days=20), 2)
    studied = [t["title"] for t in tasks if t["kind"] == "study"]
    assert len(studied) == 12  # every chapter planned once
    assert all(t["day"] < start + timedelta(days=20) for t in tasks)  # nothing on exam day
    last_days = {t["day"] for t in tasks if t["day"] >= start + timedelta(days=17)}
    assert last_days and all(t["kind"] in ("revise", "practice") for t in tasks if t["day"] in last_days)
    assert any("Catch-up" in t["title"] for t in tasks)
    assert parse_extra_topics("Physics: Optics\nRandom topic\n\n") == [("Physics", "Optics", None), ("Other", "Random topic", None)]


def test_planner_flow_and_privacy(student):
    school_profile(student, cls=10)
    start = date.today()
    resp = student.post("/planner/", data={"title": "Boards", "start_date": start.isoformat(),
                                           "exam_date": (start + timedelta(days=40)).isoformat(),
                                           "hours_per_day": "3", "subjects": ["mathematics", "science"],
                                           "extra_topics": "English: Letter writing"}, follow_redirects=True)
    assert b"Your study plan is ready" in resp.data and b"Real Numbers" in resp.data
    plan = StudyPlan.query.one()
    assert any(t.chapter_url and t.chapter_url.startswith("/syllabus/cbse-10/") for t in plan.tasks)
    task = plan.tasks[0]
    r = student.post(f"/planner/task/{task.id}/toggle", headers={"X-Requested-With": "fetch"})
    assert r.get_json()["done"] is True
    # Another student cannot see or tick it.
    student.post("/auth/logout")
    register(student, name="Ravi", email="ravi@example.com")
    assert student.get(f"/planner/{plan.id}").status_code == 404
    assert student.post(f"/planner/task/{task.id}/toggle").status_code == 404
    assert student.post(f"/planner/{plan.id}/delete").status_code == 404


def test_planner_rejects_bad_dates(student):
    d = date.today()
    resp = student.post("/planner/", data={"title": "x", "start_date": d.isoformat(), "exam_date": d.isoformat(),
                                           "hours_per_day": "2", "extra_topics": "Maths: Algebra"})
    assert b"must be after the start date" in resp.data and StudyPlan.query.count() == 0


def test_account_delete_removes_plans(student):
    start = date.today()
    student.post("/planner/", data={"title": "P", "start_date": start.isoformat(),
                                    "exam_date": (start + timedelta(days=10)).isoformat(), "hours_per_day": "1",
                                    "extra_topics": "Maths: Algebra"})
    export = student.get("/profile/export").data
    assert b'"study_plans"' in export and b"Algebra" in export
    student.post("/profile/delete", data={"del-password": "secret123", "del-confirm_text": "DELETE"})
    assert StudyPlan.query.count() == 0 and StudyTask.query.count() == 0


# ---------------- Careers ----------------
def test_careers_for_all_streams(student):
    page = student.get("/careermap/").data
    for name in (b"Doctor (MBBS)", b"Chartered Accountant", b"Teacher", b"Lawyer", b"Graphic Designer"):
        assert name in page


# ---------------- Password reset ----------------
def test_password_reset_flow(client, app, caplog):
    register(client)
    client.post("/auth/logout")
    caplog.set_level("WARNING")
    resp = client.post("/auth/forgot", data={"email": "asha@example.com"}, follow_redirects=True)
    assert b"If an account exists" in resp.data
    link = re.search(r"(/auth/reset/[\w.-]+)", caplog.text).group(1)
    # Unknown email: same message, nothing sent.
    caplog.clear()
    resp = client.post("/auth/forgot", data={"email": "nobody@example.com"}, follow_redirects=True)
    assert b"If an account exists" in resp.data and "/auth/reset/" not in caplog.text

    resp = client.post(link, data={"password": "newpass123", "confirm": "newpass123"}, follow_redirects=True)
    assert b"Your password was changed" in resp.data
    assert login(client, password="newpass123").status_code == 302
    client.post("/auth/logout")
    # The same link cannot be used twice.
    resp = client.post(link, data={"password": "other12345", "confirm": "other12345"}, follow_redirects=True)
    assert b"invalid or has expired" in resp.data
    assert client.get("/auth/reset/garbage").status_code == 302
