"""Admin pages. Admins manage accounts and career data and see ONLY aggregate numbers.

Privacy rule: there is no admin page that shows a student's documents, document text,
marks, answers or reports. Admins see counts and totals, never content."""
from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from ..extensions import db
from ..models import (AIAnalysisHistory, CareerProfile, CareerRecommendation, Document, LearningProgress,
                      LearningRoadmap, StudentSkill, Subject, User)
from ..models.user import ROLE_STUDENT
from ..modules.careermap.catalog import ensure_seeded
from ..modules.documind.forms import ActionForm
from ..modules.edupredict.predictor import load_metrics
from ..services.security import admin_required

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.before_request
@login_required
@admin_required
def _guard():
    """Every admin URL needs a logged-in admin (403 for students)."""


def _grouped(column):
    return dict(db.session.query(column, func.count()).group_by(column).all())


@bp.route("/")
def index():
    since = datetime.now(timezone.utc) - timedelta(days=30)
    students = User.query.filter_by(role=ROLE_STUDENT)
    # Most common best-match career: one row per student (their highest score). Counts only, no names.
    best = {}
    for rec in CareerRecommendation.query.all():
        if rec.student_id not in best or rec.matching_score > best[rec.student_id].matching_score:
            best[rec.student_id] = rec
    top_careers = {}
    for rec in best.values():
        top_careers[rec.career.career_name] = top_careers.get(rec.career.career_name, 0) + 1
    tasks_total = LearningProgress.query.count()
    tasks_done = LearningProgress.query.filter_by(completion_status=True).count()
    stats = {
        "students": students.count(),
        "new_students": students.filter(User.created_at >= since).count(),
        "admins": User.query.filter(User.role != ROLE_STUDENT).count(),
        "disabled": User.query.filter_by(is_disabled=True).count(),
        "documents": Document.query.count(),
        "storage_mb": round((db.session.query(func.coalesce(func.sum(Document.file_size), 0)).scalar() or 0) / 1e6, 2),
        "analyses": AIAnalysisHistory.query.count(),
        "subjects": Subject.query.count(),
        "skills": StudentSkill.query.count(),
        "roadmaps": LearningRoadmap.query.filter_by(is_active=True).count(),
        "task_completion": round(tasks_done * 100 / tasks_total) if tasks_total else None,
    }
    return render_template(
        "admin/index.html", stats=stats,
        doc_types=_grouped(Document.file_type), doc_status=_grouped(Document.processing_status),
        by_module=_grouped(AIAnalysisHistory.module_name), by_method=_grouped(AIAnalysisHistory.method),
        top_careers=sorted(top_careers.items(), key=lambda kv: -kv[1]), metrics=load_metrics())


@bp.route("/users")
def users():
    q = (request.args.get("q") or "").strip()[:100]
    query = User.query
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(func.lower(User.name).like(like) | func.lower(User.email).like(like))
    rows = query.order_by(User.created_at.desc()).limit(200).all()
    ids = [u.id for u in rows]
    doc_counts = dict(db.session.query(Document.student_id, func.count()).filter(Document.student_id.in_(ids))
                      .group_by(Document.student_id).all()) if ids else {}
    subj_counts = dict(db.session.query(Subject.student_id, func.count()).filter(Subject.student_id.in_(ids))
                       .group_by(Subject.student_id).all()) if ids else {}
    return render_template("admin/users.html", users=rows, q=q, doc_counts=doc_counts, subj_counts=subj_counts,
                           action_form=ActionForm())


@bp.route("/users/<int:user_id>/toggle", methods=["POST"])
def toggle_user(user_id):
    if not ActionForm().validate_on_submit():
        abort(400)
    user = db.session.get(User, user_id) or abort(404)
    if user.id == current_user.id or user.is_admin:
        flash("Admin accounts cannot be disabled here.", "warning")
    else:
        user.is_disabled = not user.is_disabled
        db.session.commit()
        flash(f"{user.name} is now {'disabled' if user.is_disabled else 'active'}.", "success")
    return redirect(url_for("admin.users", q=request.args.get("q", "")))


@bp.route("/careers", methods=["GET", "POST"])
def careers():
    ensure_seeded()
    if request.method == "POST":
        if not ActionForm().validate_on_submit():
            abort(400)
        career = db.session.get(CareerProfile, request.form.get("career_id", type=int)) or abort(404)
        description = (request.form.get("career_description") or "").strip()
        if request.form.get("action") == "toggle":
            career.is_active = not career.is_active
            flash(f"{career.career_name} is now {'shown to' if career.is_active else 'hidden from'} students.", "success")
        elif 20 <= len(description) <= 1000:
            career.career_description = description
            flash(f"Saved {career.career_name}.", "success")
        else:
            flash("Description must be 20 to 1000 characters.", "danger")
        db.session.commit()
        return redirect(url_for("admin.careers"))
    return render_template("admin/careers.html", careers=CareerProfile.query.order_by(CareerProfile.career_name).all(),
                           action_form=ActionForm())
