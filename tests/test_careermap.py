import io

import pytest

from app.models import (CareerProfile, LearningProgress, LearningRoadmap, Resume, Skill, StudentSkill, User)
from app.modules.careermap.catalog import _load, ensure_seeded
from app.modules.careermap.matching import recommend, skill_gap
from app.modules.careermap.resume_parser import parse_resume
from tests import samples
from tests.conftest import register


def upload_resume(client, data=None, name="resume.docx"):
    return client.post("/careermap/resume", data={"file": (io.BytesIO(data or samples.make_resume_docx()), name)},
                       content_type="multipart/form-data", follow_redirects=True)


@pytest.fixture()
def student(client):
    register(client)
    return client


def test_seed_is_idempotent(app):
    ensure_seeded()
    n_skills, n_careers = Skill.query.count(), CareerProfile.query.count()
    ensure_seeded()
    assert Skill.query.count() == n_skills > 50
    assert CareerProfile.query.count() == n_careers == len(_load("careers.json")) >= 20


def test_resume_parser_sections_and_skills(app):
    ensure_seeded()
    text = "\n".join([h] + lines for h, lines in [] ) if False else "\n".join(
        line for h, lines in samples.RESUME_SECTIONS for line in [h] + lines)
    data = parse_resume(text)
    assert data["name"] == "Priya Sharma"
    assert data["email"] == "priya.sharma@example.com"
    assert "github.com/priya-dev" in data["links"]
    assert {"education", "projects", "experience", "skills", "certifications"} <= set(data["sections_found"])
    skills = data["skills"]
    assert skills["Java"]["level"] == 1                     # only listed
    assert skills["Flask"]["level"] == 2                    # used in a project
    assert skills["Python"]["level"] == 3                   # used 3+ times / certified
    assert "Scikit-learn" in skills and "Model Evaluation" in skills
    assert "JavaScript" not in skills                       # "Java" must not match "JavaScript" and vice versa
    assert any("8.4" in str(s) for s in data["education_scores"])


def test_resume_upload_adds_skills_and_respects_manual_edits(student, app):
    ensure_seeded()
    user = User.query.one()
    python = Skill.query.filter_by(skill_name="Python").one()
    student.post("/careermap/skills", data={"skill_id": python.id, "level": 1})   # student says Beginner
    resp = upload_resume(student)
    assert b"skills in your resume" in resp.data
    assert Resume.query.count() == 1
    row = StudentSkill.query.filter_by(student_id=user.id, skill_id=python.id).one()
    assert row.proficiency_level == 1 and row.evidence_source == "manual"   # not overwritten
    assert StudentSkill.query.filter_by(student_id=user.id).count() > 8
    assert b"Priya Sharma" in resp.data


def test_resume_rejects_other_file_types(student):
    resp = upload_resume(student, samples.make_txt(), "resume.txt")
    assert b"Only PDF, DOCX, PPTX and TXT" in resp.data or b"not allowed" in resp.data.lower() or b"Only" in resp.data
    assert Resume.query.count() == 0


def test_recommendations_are_explained_and_ranked(student):
    upload_resume(student)
    page = student.get("/careermap/").data.decode()
    assert "Best match" in page and "required skills" in page
    user = User.query.one()
    results = recommend(user, Resume.query.one().extracted_data, save=False)
    scores = [r["score"] for r in results]
    assert scores == sorted(scores, reverse=True)
    top = [r["career"].career_name for r in results[:3]]
    assert "Machine Learning Engineer" in top or "Data Scientist" in top or "Data Analyst" in top
    assert all(0 <= s <= 100 for s in scores)
    assert results[0]["explanation"]["reasons"]


def test_skill_gap_and_roadmap(student):
    upload_resume(student)
    user = User.query.one()
    career = CareerProfile.query.filter_by(career_name="Machine Learning Engineer").one()
    gap = skill_gap(user.id, career)
    assert "Deep Learning" in [m["skill"] for m in gap["missing"]]
    assert "Python" in [e["skill"] for e in gap["existing"]]
    assert gap["missing"][0]["priority"] in ("High", "Medium", "Low")
    page = student.get(f"/careermap/career/{career.id}").data
    assert b"Missing skills" in page and b"Suggested learning order" in page

    resp = student.post(f"/careermap/career/{career.id}/roadmap", follow_redirects=True)
    assert b"Stage 1" in resp.data and b"Learn Deep Learning" in resp.data
    roadmap = LearningRoadmap.query.one()
    done = [t for t in roadmap.tasks if t.completion_status]
    assert any("Python" in t.task_name for t in done)          # known skill pre-ticked
    assert 0 < roadmap.progress_pct < 100

    task = next(t for t in roadmap.tasks if not t.completion_status)
    r = student.post(f"/careermap/progress/{task.id}/toggle", headers={"X-Requested-With": "fetch"})
    assert r.json["done"] is True and r.json["progress"] > 0
    assert LearningProgress.query.filter_by(id=task.id).one().completion_status is True


def test_roadmap_adapts_to_student(client):
    register(client, name="Asha", email="a@example.com")
    upload_resume(client)
    career = CareerProfile.query.filter_by(career_name="Machine Learning Engineer").one()
    client.post(f"/careermap/career/{career.id}/roadmap")
    a_roadmap = LearningRoadmap.query.one()
    a_done = sum(t.completion_status for t in a_roadmap.tasks)
    client.post("/auth/logout")
    register(client, name="Ravi", email="b@example.com")
    client.post(f"/careermap/career/{career.id}/roadmap")
    b_roadmap = LearningRoadmap.query.filter(LearningRoadmap.id != a_roadmap.id).one()
    b_done = sum(t.completion_status for t in b_roadmap.tasks)
    assert a_done > b_done == 0   # different students get different roadmaps


def test_academic_marks_feed_career_matching(student):
    ensure_seeded()
    student.post("/edupredict/records", data={"subject_name": "Machine Learning", "semester": 5, "credits": 4,
                                             "internal_marks": 27, "internal_max": 30, "external_marks": 65, "external_max": 70})
    user = User.query.one()
    results = {r["career"].career_name: r for r in recommend(user, None, save=False)}
    ml = results["Machine Learning Engineer"]["explanation"]
    assert "academics" in ml["parts"] and ml["parts"]["academics"] > 80
    assert any("Machine Learning (" in reason for reason in ml["reasons"])


def test_careermap_data_is_private(client):
    register(client, name="Asha", email="a@example.com")
    upload_resume(client)
    career = CareerProfile.query.first()
    client.post(f"/careermap/career/{career.id}/roadmap")
    roadmap = LearningRoadmap.query.one()
    task = roadmap.tasks[0]
    skill_row = StudentSkill.query.first()
    client.post("/auth/logout")
    register(client, name="Ravi", email="b@example.com")
    assert client.get(f"/careermap/roadmaps/{roadmap.id}").status_code == 404
    assert client.post(f"/careermap/progress/{task.id}/toggle").status_code == 404
    assert client.post(f"/careermap/skills/{skill_row.id}/delete").status_code == 404
    assert b"Priya" not in client.get("/careermap/resume").data
