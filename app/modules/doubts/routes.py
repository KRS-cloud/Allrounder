"""Doubt solver page and history (each student sees only their own doubts)."""
import logging

from flask import Blueprint, flash, render_template, request
from flask_login import current_user, login_required

from ...extensions import db, limiter
from ...models import AIAnalysisHistory, Document
from ...services import llm
from ...services.profile_service import get_or_create_profile
from .forms import DoubtForm
from .solver import solve

bp = Blueprint("doubts", __name__, url_prefix="/doubts")
log = logging.getLogger(__name__)


def _history():
    return (AIAnalysisHistory.query.filter_by(student_id=current_user.id, module_name="doubts")
            .order_by(AIAnalysisHistory.created_at.desc()).limit(10).all())


def _notes_only(question):
    from ..documind.qa import answer_question

    r = answer_question(current_user.id, question, use_llm=False)
    return {"answer": r.get("answer"), "method": "extractive", "found": r.get("found", False),
            "notes": [{"id": s["id"], "document": s["document"], "location": s["location"], "text": s["text"][:700]}
                      for s in r.get("sources", [])],
            "reason": None if r.get("found") else "Your uploaded notes do not answer this yet."}


@bp.route("/", methods=["GET", "POST"])
@login_required
@limiter.limit("20 per minute", methods=["POST"])
def index():
    form = DoubtForm()
    if request.method == "GET":
        form.subject.data = (request.args.get("subject") or "")[:120] or None
        form.topic.data = (request.args.get("topic") or "")[:200] or None
    profile = get_or_create_profile(current_user)
    result = None
    if form.validate_on_submit():
        question = form.question.data.strip()
        try:
            result = solve(current_user, profile, question, (form.subject.data or "").strip() or None,
                           (form.topic.data or "").strip() or None, form.use_notes.data)
        except llm.LLMError as exc:
            log.warning("Doubt solver LLM failed: %s", exc)
            flash(f"The AI model could not answer ({exc}). Searching your notes instead.", "warning")
            result = _notes_only(question)
        if result is not None:
            result["question"] = question
            result["subject"] = form.subject.data
            result["topic"] = form.topic.data
            if result.get("found"):
                db.session.add(AIAnalysisHistory(student_id=current_user.id, module_name="doubts",
                                                 analysis_type="doubt", title=question[:255],
                                                 method=result["method"], result=result))
                db.session.commit()
    has_notes = Document.query.filter_by(student_id=current_user.id, processing_status="ready").count() > 0
    return render_template("doubts/index.html", form=form, result=result, history=_history(), profile=profile,
                           llm_enabled=llm.is_enabled(), has_notes=has_notes)


@bp.route("/<int:item_id>")
@login_required
def item(item_id):
    record = AIAnalysisHistory.query.filter_by(id=item_id, student_id=current_user.id,
                                               module_name="doubts").first_or_404()
    profile = get_or_create_profile(current_user)
    return render_template("doubts/index.html", form=DoubtForm(), result=record.result, history=_history(),
                           profile=profile, llm_enabled=llm.is_enabled(), has_notes=True, record=record)
