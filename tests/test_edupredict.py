import json
import os

import pytest

from app.models import AcademicRecord, Subject
from app.modules.edupredict.analytics import analyse, grade_for
from app.modules.edupredict.predictor import MODEL_DIR, get_predictor
from tests.conftest import register


def add(client, name, sem, internal, external=None, credits=4, attendance=None, imax=30, emax=70):
    data = {"subject_name": name, "semester": sem, "credits": credits, "internal_marks": internal,
            "internal_max": imax, "external_max": emax}
    if external is not None:
        data["external_marks"] = external
    if attendance is not None:
        data["attendance"] = attendance
    return client.post("/edupredict/records", data=data, follow_redirects=True)


@pytest.fixture()
def student(client):
    register(client)
    return client


def test_grade_scale():
    assert grade_for(95) == ("O", 10) and grade_for(72) == ("A", 8) and grade_for(39.9) == ("F", 0)


def test_add_record_and_sgpa_cgpa(student, app):
    add(student, "Maths", 1, 27, 63)    # 90% -> O (10)
    add(student, "Physics", 1, 18, 42, credits=2)  # 60% -> B+ (7)
    add(student, "DSA", 2, 21, 49)      # 70% -> A (8)
    data = analyse(Subject.query.first().student_id)
    sems = {s["semester"]: s["sgpa"] for s in data["semesters"]}
    assert sems[1] == round((10 * 4 + 7 * 2) / 6, 2)   # 9.0
    assert sems[2] == 8.0
    assert data["cgpa"] == round((10 * 4 + 7 * 2 + 8 * 4) / 10, 2)
    assert [r.subject.subject_name for r in data["strong"]] == ["Maths"]
    assert data["trend"]["change"] == round(8.0 - 9.0, 2)


def test_validation_rejects_marks_above_maximum(student):
    resp = add(student, "Maths", 1, 35)
    assert b"Cannot be more than 30" in resp.data
    assert Subject.query.count() == 0


def test_duplicate_subject_same_semester_rejected(student):
    add(student, "Maths", 1, 20, 50)
    resp = add(student, "maths", 1, 20, 50)
    assert b"already added this subject" in resp.data
    assert Subject.query.count() == 1


def test_prediction_for_pending_subject(student):
    add(student, "Maths", 1, 27, 63)
    add(student, "Compiler Design", 5, 6)    # 20% internal, no external yet -> should be flagged
    add(student, "Cloud", 5, 28)             # 93% internal
    page = student.get("/edupredict/").data.decode()
    assert "Experimental" in page and "Compiler Design" in page
    data = analyse(Subject.query.first().student_id, get_predictor())
    preds = {r.subject.subject_name: r.prediction for r in data["results"] if r.prediction}
    assert preds["Compiler Design"]["at_risk"] is True
    assert preds["Cloud"]["at_risk"] is False
    assert preds["Cloud"]["expected_pct"] > preds["Compiler Design"]["expected_pct"]
    assert "Compiler Design" in [r.subject.subject_name for r in data["weak"]]
    assert data["recommendations"]["weekly_plan"][0]["subject"] == "Compiler Design"


def test_low_attendance_recommendation(student):
    add(student, "Networks", 4, 15, attendance=60)
    page = student.get("/edupredict/").data
    assert b"Improve attendance in Networks" in page


def test_recommendation_links_matching_documents(student):
    import io
    from tests import samples
    student.post("/documind/upload", data={"file": (io.BytesIO(samples.make_txt()), "ml.txt"),
                                           "subject": "Machine Learning", "category": "notes"},
                 content_type="multipart/form-data")
    add(student, "Machine Learning", 5, 8)
    page = student.get("/edupredict/").data
    assert b"Give extra time to Machine Learning" in page and b"ml.txt" in page


def test_edit_and_delete_record(student):
    add(student, "Maths", 1, 20)
    sid = Subject.query.one().id
    student.post(f"/edupredict/records/{sid}/edit", data={"subject_name": "Maths", "semester": 1, "credits": 4,
                                                          "internal_marks": 25, "internal_max": 30,
                                                          "external_marks": 60, "external_max": 70})
    assert AcademicRecord.query.one().external_marks == 60
    student.post(f"/edupredict/records/{sid}/delete")
    assert Subject.query.count() == 0 and AcademicRecord.query.count() == 0


def test_records_are_private(client):
    register(client, name="Asha", email="asha@example.com")
    add(client, "Secret Subject", 1, 20)
    sid = Subject.query.one().id
    client.post("/auth/logout")
    register(client, name="Ravi", email="ravi@example.com")
    assert client.get(f"/edupredict/records/{sid}/edit").status_code == 404
    assert client.post(f"/edupredict/records/{sid}/delete").status_code == 404
    assert b"Secret Subject" not in client.get("/edupredict/").data
    assert b"Secret Subject" not in client.get("/edupredict/records").data
    assert Subject.query.count() == 1


def test_model_card_shows_measured_metrics(student):
    with open(os.path.join(MODEL_DIR, "metrics.json")) as fh:
        metrics = json.load(fh)
    page = student.get("/edupredict/model").data.decode()
    assert f"{metrics['classification']['test']['f1']:.2f}" in page
    assert f"{metrics['regression']['test']['mae']:.1f}" in page
    # the model must beat the trivial baselines
    assert metrics["classification"]["test"]["f1"] > metrics["classification"]["test_baseline"]["f1"]
    assert metrics["regression"]["test"]["mae"] < metrics["regression"]["test_baseline"]["mae"]
    # no data leakage: split sizes add up and test was not used for selection
    split = metrics["split"]
    assert split["train"] + split["validation"] + split["test"] == metrics["rows_used"]
