"""Study planner pages. Every plan and task is checked against the logged-in student."""
from datetime import date

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ...extensions import db, limiter
from ...models import StudyPlan, StudyTask
from ...services.profile_service import get_or_create_profile
from ..documind.forms import ActionForm
from ..syllabus import catalog
from .forms import PlanForm
from .scheduler import build_schedule, parse_extra_topics

bp = Blueprint("planner", __name__, url_prefix="/planner")

MAX_PLANS = 20


def _own_plan(plan_id):
    return StudyPlan.query.filter_by(id=plan_id, student_id=current_user.id).first_or_404()


@bp.route("/", methods=["GET", "POST"])
@login_required
@limiter.limit("20 per hour", methods=["POST"])
def index():
    profile = get_or_create_profile(current_user)
    track = catalog.suggest_track(profile)
    form = PlanForm()
    subjects = catalog.subjects_for(track, profile) if track else []
    if track and track["level"] == "college" and profile.current_semester:
        mine = [s for s in subjects if s.get("semester") == profile.current_semester]
        subjects = mine + [s for s in subjects if s not in mine]
    form.subjects.choices = [(s["slug"], s["name"]) for s in subjects]
    plans = StudyPlan.query.filter_by(student_id=current_user.id).order_by(StudyPlan.created_at.desc()).all()

    if form.validate_on_submit():
        items = []
        chosen = set(form.subjects.data or [])
        for s in subjects:
            if s["slug"] in chosen:
                for n, chapter in enumerate(s["chapters"], start=1):
                    items.append((s["name"], chapter, url_for("syllabus.chapter", track_id=track["id"],
                                                               slug=s["slug"], number=n)))
        items += parse_extra_topics(form.extra_topics.data)
        if not items:
            flash("Pick at least one subject or type at least one topic.", "warning")
        elif len(plans) >= MAX_PLANS:
            flash(f"You can keep up to {MAX_PLANS} plans. Delete an old one first.", "warning")
        else:
            plan = StudyPlan(student_id=current_user.id, title=form.title.data.strip(),
                             start_date=form.start_date.data, exam_date=form.exam_date.data,
                             hours_per_day=form.hours_per_day.data)
            for t in build_schedule(items, form.start_date.data, form.exam_date.data, form.hours_per_day.data):
                plan.tasks.append(StudyTask(**t))
            StudyPlan.query.filter_by(student_id=current_user.id, is_active=True).update({"is_active": False})
            db.session.add(plan)
            db.session.commit()
            flash("Your study plan is ready.", "success")
            return redirect(url_for("planner.view", plan_id=plan.id))
    return render_template("planner/index.html", form=form, plans=plans, track=track, action_form=ActionForm())


@bp.route("/<int:plan_id>")
@login_required
def view(plan_id):
    plan = _own_plan(plan_id)
    days = {}
    for t in plan.tasks:
        days.setdefault(t.day, []).append(t)
    return render_template("planner/view.html", plan=plan, days=sorted(days.items()), today=date.today(),
                           action_form=ActionForm())


@bp.route("/task/<int:task_id>/toggle", methods=["POST"])
@login_required
def toggle(task_id):
    if not ActionForm().validate_on_submit():
        abort(400)
    task = (StudyTask.query.join(StudyPlan).filter(StudyTask.id == task_id, StudyPlan.student_id == current_user.id)
            .first_or_404())
    task.done = not task.done
    db.session.commit()
    if request.headers.get("X-Requested-With") == "fetch":
        return jsonify(done=task.done, progress=task.plan.progress)
    return redirect(url_for("planner.view", plan_id=task.plan_id, _anchor=f"d{task.day.isoformat()}"))


@bp.route("/<int:plan_id>/delete", methods=["POST"])
@login_required
def delete(plan_id):
    if not ActionForm().validate_on_submit():
        abort(400)
    plan = _own_plan(plan_id)
    db.session.delete(plan)
    db.session.commit()
    flash("Plan deleted.", "success")
    return redirect(url_for("planner.index"))
