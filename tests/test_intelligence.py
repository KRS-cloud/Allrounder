"""Phase 5: centralized intelligence engine, unified dashboard and development report."""
import io

import pytest
from flask import url_for

from app.models import AIAnalysisHistory, Skill, User
from app.modules.careermap.catalog import ensure_seeded
from app.services import intelligence
from tests import samples
from tests.conftest import register


def add_marks(client, name, sem, internal, external=None, attendance=None):
    data = {"subject_name": name, "semester": sem, "credits": 4, "internal_marks": internal, "internal_max": 30,
            "external_max": 70}
    if external is not None:
        data["external_marks"] = external
    if attendance is not None:
        data["attendance"] = attendance
    return client.post("/edupredict/records", data=data, follow_redirects=True)


def upload_notes(client, subject="Machine Learning"):
    return client.post("/documind/upload", data={"file": (io.BytesIO(samples.make_txt()), "ml_notes.txt"),
                                                 "subject": subject, "category": "notes"},
                       content_type="multipart/form-data", follow_redirects=True)


def add_skill(client, name, level=2):
    skill = Skill.query.filter_by(skill_name=name).one()
    client.post("/careermap/skills", data={"skill_id": skill.id, "level": level})


@pytest.fixture()
def student(client):
    register(client)
    ensure_seeded()
    return client


def test_empty_dashboard_asks_for_missing_inputs(student):
    html = student.get("/dashboard").get_data(as_text=True)
    assert "Your next steps" in html
    assert "Add your subject marks" in html
    assert "Upload your resume or add skills" in html
    assert "Upload your study notes" in html


def test_cross_module_suggestions(student, app):
    add_marks(student, "Machine Learning", 3, 8, 20)        # 40%: weak
    add_marks(student, "Data Structures", 3, 27, 60)        # 87%: strong
    add_marks(student, "Operating Systems", 4, 20, attendance=60)
    upload_notes(student)
    for s in ("Python", "SQL", "Pandas", "NumPy", "Machine Learning"):
        add_skill(student, s)
    user = User.query.one()
    with app.test_request_context():
        snap = intelligence.snapshot(user)
        steps = intelligence.suggestions(snap, url_for, limit=20)
    titles = [s["title"] for s in steps]
    assert snap["top_career"] is not None
    ml = next(s for s in steps if "Machine Learning" in s["title"] and s["priority"] >= 90)
    assert "EduPredict" in ml["sources"]
    assert "DocuMind" in ml["sources"] or "CareerMap" in ml["sources"]   # combined with another module
    assert any("attendance" in t.lower() for t in titles)
    assert [s["priority"] for s in steps] == sorted([s["priority"] for s in steps], reverse=True)
    assert all(s["why"] for s in steps)                                 # every step explains itself
    assert not any("Add your subject marks" in t for t in titles)


def test_report_page_and_save(student, app):
    add_marks(student, "Machine Learning", 3, 25, 60)
    add_skill(student, "Python", 3)
    resp = student.get("/report")
    assert resp.status_code == 200 and b"Student development report" in resp.data
    resp = student.post("/report/save", follow_redirects=True)
    assert b"Report saved" in resp.data
    item = AIAnalysisHistory.query.filter_by(module_name="intelligence").one()
    assert item.method == "rules" and item.result["academic"]["subjects"] == 1
    assert "Python" in item.result["skills"]
    assert student.get(f"/report/{item.id}").status_code == 200
    assert b"Development report" in student.get("/dashboard").data   # appears in recent analyses


def test_reports_and_dashboard_are_private(student, client, app):
    add_marks(student, "Secret Subject Alpha", 1, 20, 50)
    student.post("/report/save")
    item_id = AIAnalysisHistory.query.filter_by(module_name="intelligence").one().id
    client.post("/auth/logout")
    register(client, name="Ravi Kumar", email="ravi@example.com")
    assert client.get(f"/report/{item_id}").status_code == 404
    assert b"Secret Subject Alpha" not in client.get("/dashboard").data
    assert b"Secret Subject Alpha" not in client.get("/report").data


def test_report_requires_login(client):
    assert client.get("/report").status_code == 302
    assert client.post("/report/save").status_code in (302, 400)
