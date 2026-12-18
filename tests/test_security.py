"""Phase 6: security and privacy tests across all modules."""
import io
import json
import os

import pytest

from app.extensions import db
from app.models import (AIAnalysisHistory, Document, LearningProgress, LearningRoadmap, Skill, StudentSkill,
                        Subject, User)
from app.models.user import ROLE_ADMIN
from app.modules.careermap.catalog import ensure_seeded
from tests import samples
from tests.conftest import login, register

PUBLIC = {"dashboard.home", "auth.login", "auth.register", "auth.forgot", "auth.reset", "static"}


def make_admin(email="admin@example.com", password="admin12345"):
    admin = User(name="Admin User", email=email, role=ROLE_ADMIN)
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()
    return admin


@pytest.fixture()
def owner_ids(client, app):
    """Student A creates data in every module; returns the ids, then logs out."""
    register(client)
    ensure_seeded()
    client.post("/documind/upload", data={"file": (io.BytesIO(samples.make_txt()), "private_notes.txt"),
                                          "subject": "Machine Learning", "category": "notes"},
                content_type="multipart/form-data")
    doc = Document.query.one()
    client.post(f"/documind/{doc.id}/summary")
    client.post(f"/documind/{doc.id}/quiz")
    client.post("/edupredict/records", data={"subject_name": "Zeta Secret Studies", "semester": 3, "credits": 4,
                                             "internal_marks": 20, "internal_max": 30, "external_max": 70})
    python = Skill.query.filter_by(skill_name="Python").one()
    client.post("/careermap/skills", data={"skill_id": python.id, "level": 2})
    client.post("/careermap/career/1/roadmap")
    client.post("/report/save")
    ids = {
        "doc": doc.id,
        "summary": AIAnalysisHistory.query.filter_by(analysis_type="summary").one().id,
        "quiz": AIAnalysisHistory.query.filter_by(analysis_type="quiz").one().id,
        "report": AIAnalysisHistory.query.filter_by(module_name="intelligence").one().id,
        "subject": Subject.query.one().id,
        "skill_row": StudentSkill.query.one().id,
        "roadmap": LearningRoadmap.query.one().id,
        "task": LearningProgress.query.first().id,
    }
    client.post("/auth/logout")
    return ids


def test_every_private_page_needs_login(app, client):
    for rule in app.url_map.iter_rules():
        if rule.endpoint in PUBLIC:
            continue
        url = rule.build({a: 1 for a in rule.arguments})[1] if rule.arguments else rule.rule
        method = "GET" if "GET" in rule.methods else "POST"
        resp = client.open(url, method=method)
        assert resp.status_code in (302, 401, 400), f"{method} {url} -> {resp.status_code}"
        if resp.status_code == 302:
            assert "/auth/login" in resp.headers["Location"]


def test_other_student_cannot_reach_any_private_item(client, owner_ids, app):
    register(client, name="Ravi Kumar", email="ravi@example.com")
    i = owner_ids
    gets = [f"/documind/{i['doc']}", f"/documind/{i['doc']}/download", f"/documind/history/{i['summary']}",
            f"/documind/practice/{i['quiz']}", f"/report/{i['report']}", f"/edupredict/records/{i['subject']}/edit",
            f"/careermap/roadmaps/{i['roadmap']}"]
    posts = [f"/documind/{i['doc']}/summary", f"/documind/{i['doc']}/quiz", f"/documind/{i['doc']}/delete",
             f"/edupredict/records/{i['subject']}/delete", f"/careermap/skills/{i['skill_row']}/delete",
             f"/careermap/progress/{i['task']}/toggle"]
    for url in gets:
        assert client.get(url).status_code == 404, url
    for url in posts:
        assert client.post(url).status_code == 404, url
    # Nothing was changed or deleted
    assert db.session.get(Document, i["doc"]) is not None
    assert db.session.get(Subject, i["subject"]) is not None
    assert db.session.get(StudentSkill, i["skill_row"]) is not None
    assert db.session.get(LearningProgress, i["task"]).completion_status in (True, False)
    # Search and Q&A only use your own documents
    resp = client.post("/documind/ask", data={"question": "What is overfitting and regularization?"},
                       follow_redirects=True)
    assert b"private_notes.txt" not in resp.data
    for page in ("/dashboard", "/report", "/documind/", "/edupredict/", "/careermap/"):
        assert b"private_notes" not in client.get(page).data, page
    export = json.loads(client.get("/profile/export").data)
    assert export["documents"] == [] and export["subjects"] == []


def test_security_headers(client):
    resp = client.get("/auth/login")
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    csp = resp.headers["Content-Security-Policy"]
    assert "script-src 'self' 'nonce-" in csp and "frame-ancestors 'none'" in csp
    nonce = csp.split("'nonce-")[1].split("'")[0]
    assert f'nonce="{nonce}"'.encode() in resp.data


def test_download_is_attachment_and_not_sniffable(client, owner_ids):
    login(client)
    resp = client.get(f"/documind/{owner_ids['doc']}/download")
    assert resp.status_code == 200
    assert resp.headers["Content-Disposition"].startswith("attachment")
    assert resp.headers["X-Content-Type-Options"] == "nosniff"


def test_student_cannot_open_admin_pages(client):
    register(client)
    for url in ("/admin/", "/admin/users", "/admin/careers"):
        assert client.get(url).status_code == 403
    assert client.post("/admin/users/1/toggle").status_code == 403


def test_admin_sees_totals_but_no_private_content(client, owner_ids):
    make_admin()
    login(client, "admin@example.com", "admin12345")
    resp = client.get("/admin/")
    assert resp.status_code == 200 and b"Students" in resp.data
    assert b"private_notes" not in resp.data and b"Zeta Secret" not in resp.data
    users = client.get("/admin/users")
    assert b"asha@example.com" in users.data and b"private_notes" not in users.data
    # Admin still cannot open the student's document or report
    assert client.get(f"/documind/{owner_ids['doc']}").status_code == 404
    assert client.get(f"/report/{owner_ids['report']}").status_code == 404


def test_admin_can_disable_and_enable_a_student(client, owner_ids):
    student = User.query.filter_by(email="asha@example.com").one()
    make_admin()
    login(client, "admin@example.com", "admin12345")
    client.post(f"/admin/users/{student.id}/toggle")
    assert db.session.get(User, student.id).is_disabled
    client.post("/auth/logout")
    resp = login(client)
    assert b"disabled" in resp.data
    assert client.get("/dashboard").status_code == 302
    login(client, "admin@example.com", "admin12345")
    client.post(f"/admin/users/{student.id}/toggle")
    client.post("/auth/logout")
    login(client)
    assert client.get("/dashboard").status_code == 200


def test_disabled_user_is_logged_out_on_next_request(client):
    register(client)
    user = User.query.one()
    user.is_disabled = True
    db.session.commit()
    assert client.get("/dashboard").status_code == 302


def test_admin_can_edit_and_hide_a_career(client):
    ensure_seeded()
    make_admin()
    login(client, "admin@example.com", "admin12345")
    client.post("/admin/careers", data={"career_id": 1, "career_description": "A new description that is long enough."})
    client.post("/admin/careers", data={"career_id": 1, "action": "toggle"})
    from app.models import CareerProfile
    c = db.session.get(CareerProfile, 1)
    assert c.career_description.startswith("A new description") and not c.is_active


def test_change_password(client):
    register(client)
    resp = client.post("/profile/password", data={"pw-current": "wrong", "pw-password": "newpass123",
                                                   "pw-confirm": "newpass123"})
    assert resp.status_code == 400 and b"Current password is wrong" in resp.data
    client.post("/profile/password", data={"pw-current": "secret123", "pw-password": "newpass123",
                                           "pw-confirm": "newpass123"}, follow_redirects=True)
    client.post("/auth/logout")
    assert b"Invalid email or password" in login(client).data
    assert login(client, password="newpass123").status_code in (200, 302)
    assert client.get("/dashboard").status_code == 200


def test_export_contains_own_data(client, owner_ids):
    login(client)
    resp = client.get("/profile/export")
    assert resp.headers["Content-Disposition"].startswith("attachment")
    data = json.loads(resp.data)
    assert data["account"]["email"] == "asha@example.com"
    assert data["documents"][0]["name"] == "private_notes.txt"
    assert data["subjects"][0]["name"] == "Zeta Secret Studies"
    assert "password" not in resp.get_data(as_text=True).lower()


def test_delete_account_removes_rows_and_files(client, owner_ids, app):
    login(client)
    user = User.query.filter_by(email="asha@example.com").one()
    upload_dir = os.path.join(app.config["UPLOAD_FOLDER"], str(user.id))
    assert os.listdir(upload_dir)
    resp = client.post("/profile/delete", data={"del-password": "secret123", "del-confirm_text": "delete"})
    assert resp.status_code == 400                       # must type DELETE exactly
    client.post("/profile/delete", data={"del-password": "secret123", "del-confirm_text": "DELETE"})
    db.session.expire_all()
    assert User.query.filter_by(email="asha@example.com").first() is None
    for model in (Document, Subject, StudentSkill, LearningRoadmap, LearningProgress, AIAnalysisHistory):
        assert model.query.count() == 0, model.__name__
    assert not os.path.exists(upload_dir)
    assert client.get("/dashboard").status_code == 302
