"""EduPredict pages: academic records, performance analysis, ML predictions, model card."""
from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from ...extensions import db
from ...models import AcademicRecord, Subject
from ..documind.forms import ActionForm
from .analytics import GRADE_SCALE, MIN_ATTENDANCE, STRONG_PCT, WEAK_PCT, analyse
from .forms import RecordForm
from .predictor import get_predictor, load_metrics

bp = Blueprint("edupredict", __name__, url_prefix="/edupredict")


def own_subject(subject_id):
    return Subject.query.filter_by(id=subject_id, student_id=current_user.id).first_or_404()


@bp.route("/")
@login_required
def index():
    predictor = get_predictor()
    data = analyse(current_user.id, predictor)
    charts = {
        "subjects": [{"label": f"{r.subject.subject_name} (S{r.subject.semester})", "pct": r.pct,
                      "internal": r.internal_pct, "complete": r.complete} for r in data["results"] if r.pct is not None],
        "semesters": [{"label": f"Sem {s['semester']}", "sgpa": s["sgpa"], "avg": s["avg_pct"]} for s in data["semesters"]],
    }
    return render_template("edupredict/index.html", data=data, charts=charts, model_ready=predictor is not None,
                           metrics=predictor.metrics if predictor else None, strong_pct=STRONG_PCT,
                           weak_pct=WEAK_PCT, min_attendance=MIN_ATTENDANCE)


def _fill(subject, record, form):
    subject.subject_name = form.subject_name.data.strip()
    subject.subject_code = (form.subject_code.data or "").strip() or None
    subject.semester = form.semester.data
    subject.credits = form.credits.data
    for field in ("internal_marks", "internal_max", "external_marks", "external_max", "assignment_marks",
                  "assignment_max", "attendance"):
        setattr(record, field, getattr(form, field).data)
    record.academic_year = (form.academic_year.data or "").strip() or None


def _duplicate(form, exclude_id=None):
    q = Subject.query.filter_by(student_id=current_user.id, semester=form.semester.data).filter(
        db.func.lower(Subject.subject_name) == form.subject_name.data.strip().lower())
    if exclude_id:
        q = q.filter(Subject.id != exclude_id)
    return q.first() is not None


@bp.route("/records", methods=["GET", "POST"])
@login_required
def records():
    form = RecordForm()
    if form.validate_on_submit():
        if _duplicate(form):
            form.subject_name.errors.append("You already added this subject for this semester.")
        else:
            subject = Subject(student_id=current_user.id)
            record = AcademicRecord(student_id=current_user.id, subject=subject)
            _fill(subject, record, form)
            db.session.add_all([subject, record])
            db.session.commit()
            flash(f"Added {subject.subject_name}.", "success")
            return redirect(url_for("edupredict.records"))
    subjects = (Subject.query.filter_by(student_id=current_user.id)
                .order_by(Subject.semester.desc(), Subject.subject_name).all())
    return render_template("edupredict/records.html", form=form, subjects=subjects, action_form=ActionForm())


@bp.route("/records/<int:subject_id>/edit", methods=["GET", "POST"])
@login_required
def edit_record(subject_id):
    subject = own_subject(subject_id)
    record = subject.record or AcademicRecord(student_id=current_user.id, subject=subject)
    form = RecordForm(obj=record)
    if not form.is_submitted():
        for f in ("subject_name", "subject_code", "semester", "credits"):
            getattr(form, f).data = getattr(subject, f)
    if form.validate_on_submit():
        if _duplicate(form, exclude_id=subject.id):
            form.subject_name.errors.append("You already added this subject for this semester.")
        else:
            _fill(subject, record, form)
            db.session.add(record)
            db.session.commit()
            flash("Saved.", "success")
            return redirect(url_for("edupredict.records"))
    return render_template("edupredict/edit.html", form=form, subject=subject)


@bp.route("/records/<int:subject_id>/delete", methods=["POST"])
@login_required
def delete_record(subject_id):
    if not ActionForm().validate_on_submit():
        abort(400)
    subject = own_subject(subject_id)
    name = subject.subject_name
    db.session.delete(subject)
    db.session.commit()
    flash(f"Deleted {name}.", "success")
    return redirect(url_for("edupredict.records"))


@bp.route("/model")
@login_required
def model_card():
    return render_template("edupredict/model.html", metrics=load_metrics(), grade_scale=GRADE_SCALE)
