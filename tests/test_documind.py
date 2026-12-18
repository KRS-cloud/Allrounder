import io
import os

import numpy as np
import pytest

from app.models import AIAnalysisHistory, Document, DocumentChunk
from app.modules.documind import qa as qa_module
from app.services import llm
from tests.conftest import register
from tests import samples


def upload(client, data, name, subject="Machine Learning", category="notes"):
    return client.post("/documind/upload", data={"file": (io.BytesIO(data), name), "subject": subject,
                                                 "category": category},
                       content_type="multipart/form-data", follow_redirects=True)


@pytest.fixture()
def student(client):
    register(client)
    return client


@pytest.mark.parametrize("maker,name,has_pages", [
    (samples.make_pdf, "notes.pdf", True), (samples.make_docx, "notes.docx", False),
    (samples.make_pptx, "slides.pptx", True), (samples.make_txt, "notes.txt", False)])
def test_upload_and_process_each_format(student, app, maker, name, has_pages):
    resp = upload(student, maker(), name)
    assert resp.status_code == 200
    doc = Document.query.one()
    assert doc.processing_status == "ready", doc.error_message
    assert "overfitting" in doc.extracted_text.lower()
    assert any("overfitting" in h["text"].lower() for h in doc.headings), doc.headings
    assert doc.keywords and doc.chunks
    if has_pages:
        assert {c.page_number for c in doc.chunks} == {1, 2, 3}
        assert doc.page_count == 3
    # The stored file name is random and the file is outside /static.
    assert doc.stored_name != name and len(doc.stored_name) > 30
    assert os.path.exists(os.path.join(app.config["UPLOAD_FOLDER"], str(doc.student_id), doc.stored_name))
    assert b"Key concepts" in resp.data


@pytest.mark.parametrize("data,name,message", [
    (b"MZ\x90\x00fake exe", "virus.pdf", b"not a real PDF"),
    (b"MZ\x90\x00fake exe", "virus.exe", b"Only PDF, DOCX, PPTX and TXT"),
    (b"%PDF-1.4 /JavaScript (app.alert(1))", "script.pdf", b"scripts or launch actions"),
    (samples.make_docx_with_macro(), "macro.docx", b"macros are not allowed"),
    (b"PK\x03\x04 not really a zip", "fake.docx", b"damaged"),
    (b"hello\x00world binary", "data.txt", b"plain text"),
    (b"", "empty.txt", b"empty"),
])
def test_dangerous_or_invalid_uploads_are_rejected(student, data, name, message):
    resp = upload(student, data, name)
    assert message in resp.data
    assert Document.query.count() == 0


def test_file_over_10mb_is_rejected(student):
    resp = upload(student, b"a" * (10 * 1024 * 1024 + 10), "big.txt")
    assert resp.status_code == 413


def test_duplicate_upload_is_not_processed_twice(student):
    upload(student, samples.make_txt(), "a.txt")
    resp = upload(student, samples.make_txt(), "b.txt")
    assert b"already uploaded this exact file" in resp.data
    assert Document.query.count() == 1


def test_scanned_pdf_gives_clear_message(student):
    import pymupdf as fitz
    doc = fitz.open()
    page = doc.new_page()
    page.draw_rect(fitz.Rect(50, 50, 300, 300), fill=(0, 0, 0))
    resp = upload(student, doc.tobytes(), "scan.pdf")
    assert b"scanned" in resp.data
    assert Document.query.one().processing_status == "failed"


def test_download_and_delete(student, app):
    upload(student, samples.make_pdf(), "notes.pdf")
    doc = Document.query.one()
    resp = student.get(f"/documind/{doc.id}/download")
    assert resp.status_code == 200 and resp.data.startswith(b"%PDF")
    assert "attachment" in resp.headers["Content-Disposition"]
    path = os.path.join(app.config["UPLOAD_FOLDER"], str(doc.student_id), doc.stored_name)
    student.post(f"/documind/{doc.id}/summary")
    resp = student.post(f"/documind/{doc.id}/delete", follow_redirects=True)
    assert b"were deleted" in resp.data
    assert Document.query.count() == 0 and DocumentChunk.query.count() == 0
    assert AIAnalysisHistory.query.count() == 0
    assert not os.path.exists(path)


def test_students_cannot_access_each_others_documents(client):
    register(client, name="Asha", email="asha@example.com")
    upload(client, samples.make_pdf(), "asha-notes.pdf")
    doc_id = Document.query.one().id
    client.post("/auth/logout")
    register(client, name="Ravi", email="ravi@example.com")
    for method, url in [("get", f"/documind/{doc_id}"), ("get", f"/documind/{doc_id}/download"),
                        ("post", f"/documind/{doc_id}/delete"), ("post", f"/documind/{doc_id}/summary"),
                        ("post", f"/documind/{doc_id}/quiz")]:
        assert getattr(client, method)(url).status_code == 404, url
    assert b"asha-notes.pdf" not in client.get("/documind/").data
    # Ravi's question must not be answered from Asha's notes.
    resp = client.post("/documind/ask", data={"question": "What is overfitting?", "document_id": 0})
    assert b"overfitting is a problem" not in resp.data.lower()
    assert Document.query.count() == 1


def test_question_answering_with_sources(student):
    upload(student, samples.make_pdf(), "notes.pdf")
    resp = student.post("/documind/ask", data={"question": "What is overfitting?", "document_id": 0})
    html = resp.data.decode()
    assert "Overfitting is a problem" in html
    assert "Page 2" in html          # source reference
    assert 'class="cite"' in html    # inline citation badge
    assert "Extractive" in html


def test_question_not_in_documents_says_so(student):
    upload(student, samples.make_pdf(), "notes.pdf")
    resp = student.post("/documind/ask", data={"question": "Who won the cricket world cup in 1983?", "document_id": 0})
    assert b"Not found in your documents" in resp.data


def test_extractive_summary_and_quiz(student):
    upload(student, samples.make_pdf(), "notes.pdf")
    doc = Document.query.one()
    student.post(f"/documind/{doc.id}/summary")
    summary = AIAnalysisHistory.query.filter_by(analysis_type="summary").one()
    assert summary.method == "extractive"
    assert summary.result["overview"] and summary.result["key_points"]
    # every summary sentence really appears in the document
    for s in summary.result["overview"]:
        assert s["text"] in doc.extracted_text.replace("\n", " ") or s["text"][:40] in doc.extracted_text
    page = student.get(f"/documind/{doc.id}").data
    assert b"Important points" in page

    resp = student.post(f"/documind/{doc.id}/quiz", follow_redirects=True)
    quiz = AIAnalysisHistory.query.filter_by(analysis_type="quiz").one()
    assert quiz.result["flashcards"], "definition sentences should become flashcards"
    for q in quiz.result["mcqs"]:
        assert len(q["options"]) == 4 and 0 <= q["answer_index"] < 4
    assert b"Flashcards" in resp.data


def test_llm_answer_path_uses_only_sources(student, app, monkeypatch):
    upload(student, samples.make_pdf(), "notes.pdf")
    app.config["LLM_ENABLED"] = True
    seen = {}

    def fake_generate(system, prompt, max_tokens=0):
        seen["prompt"] = prompt
        return "Overfitting means the model memorises training data [S1]."

    monkeypatch.setattr(llm, "generate", fake_generate)
    resp = student.post("/documind/ask", data={"question": "What is overfitting?", "document_id": 0})
    assert b"AI model (LLM), grounded" in resp.data
    assert "[S1]" in seen["prompt"] and "Overfitting is a problem" in seen["prompt"]

    monkeypatch.setattr(llm, "generate", lambda *a, **k: qa_module.NOT_FOUND)
    resp = student.post("/documind/ask", data={"question": "What is regularization?", "document_id": 0})
    assert b"Not found in your documents" in resp.data


def test_llm_failure_falls_back_to_extractive(student, app, monkeypatch):
    upload(student, samples.make_pdf(), "notes.pdf")
    doc = Document.query.one()
    app.config["LLM_ENABLED"] = True
    monkeypatch.setattr(llm, "generate", lambda *a, **k: "this is not json")
    resp = student.post(f"/documind/{doc.id}/summary", follow_redirects=True)
    assert b"Showing the extractive version" in resp.data
    assert AIAnalysisHistory.query.one().method == "extractive"


def test_llm_summary_json_is_parsed(student, app, monkeypatch):
    upload(student, samples.make_pdf(), "notes.pdf")
    doc = Document.query.one()
    app.config["LLM_ENABLED"] = True
    monkeypatch.setattr(llm, "generate", lambda *a, **k: '```json\n{"overview": "ML basics.", "sections": '
                        '[{"title": "Trees", "summary": "Trees split data."}], "key_points": ["Avoid overfitting"], '
                        '"difficult_concepts": [{"concept": "Boosting", "simple_explanation": "Trees fix errors."}]}\n```')
    student.post(f"/documind/{doc.id}/summary")
    record = AIAnalysisHistory.query.one()
    assert record.method == "llm" and record.result["concepts"][0]["concept"] == "Boosting"


def test_dense_search_with_faiss(student, app):
    """Exercise the Sentence-Transformer + FAISS path with a small fake encoder."""
    vocab = ["overfitting", "regularization", "tree", "forest", "supervised", "regression", "memorises"]

    def fake_encode(texts):
        rows = [[t.lower().count(w) for w in vocab] + [0.01] for t in texts]
        return np.asarray(rows, dtype="float32")

    app.config["DENSE_ENCODER"] = fake_encode
    app.config["EMBEDDING_MODEL"] = "fake-test-model"
    app.config["MIN_RELEVANCE_DENSE"] = 0.3
    upload(student, samples.make_pdf(), "notes.pdf")
    doc = Document.query.one()
    assert doc.embedding_model == "fake-test-model"
    assert os.path.exists(os.path.join(app.config["EMBEDDINGS_FOLDER"], str(doc.student_id), f"{doc.id}.npy"))
    resp = student.post("/documind/ask", data={"question": "overfitting memorises", "document_id": 0})
    assert b"Sentence Transformers + FAISS" in resp.data
    assert b"Page 2" in resp.data


def test_rate_limit_on_login(monkeypatch, tmp_path):
    from app import create_app
    from app.config import TestingConfig
    from app.extensions import db

    monkeypatch.setattr(TestingConfig, "RATELIMIT_ENABLED", True)
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        client = app.test_client()
        codes = [client.post("/auth/login", data={"email": "x@example.com", "password": "wrong123"}).status_code
                 for _ in range(12)]
        assert codes[0] == 200 and 429 in codes
        assert b"Too many requests" in client.post("/auth/login", data={"email": "x@example.com"}).data
        db.session.remove()
        db.drop_all()
