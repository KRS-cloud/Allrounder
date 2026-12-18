"""CareerMap AI pages: resume analysis, skills, career matches, skill gaps, roadmaps, progress."""
import json
import logging
from datetime import datetime, timezone

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ...extensions import db, limiter
from ...models import (AIAnalysisHistory, CareerProfile, LearningProgress, LearningRoadmap, Resume, Skill,
                       StudentSkill)
from ...services import llm
from ..documind.forms import ActionForm
from ..documind.upload_service import handle_upload
from ..documind.validation import UploadError
from .catalog import ensure_seeded
from .forms import ResumeForm, SkillForm
from .matching import (academic_notes_for, apply_resume_skills, build_roadmap, recommend, skill_gap,
                       student_skills)
from .resume_parser import parse_resume

bp = Blueprint("careermap", __name__, url_prefix="/careermap")
log = logging.getLogger(__name__)


@bp.before_request
def _seed():
    ensure_seeded()


def latest_resume(student_id):
    return Resume.query.filter_by(student_id=student_id).order_by(Resume.created_at.desc()).first()


@bp.route("/")
@login_required
def index():
    resume = latest_resume(current_user.id)
    results = recommend(current_user, resume.extracted_data if resume else None)
    skills = student_skills(current_user.id)
    return render_template("careermap/index.html", results=results, skills=skills, resume=resume,
                           roadmaps=LearningRoadmap.query.filter_by(student_id=current_user.id, is_active=True).all())


@bp.route("/resume", methods=["GET", "POST"])
@login_required
@limiter.limit("20 per hour", methods=["POST"])
def resume():
    form = ResumeForm()
    if form.validate_on_submit():
        try:
            document, duplicate = handle_upload(current_user.id, form.file.data, category="resume",
                                                allowed={"pdf", "docx"})
        except UploadError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("careermap.resume"))
        if not document.is_ready:
            flash(f"The resume text could not be read: {document.error_message}", "warning")
            return redirect(url_for("careermap.resume"))
        parsed = parse_resume(document.extracted_text)
        record = Resume.query.filter_by(document_id=document.id).first()
        if record is None:
            record = Resume(student_id=current_user.id, document_id=document.id, extracted_data=parsed)
            db.session.add(record)
        else:
            record.extracted_data = parsed
            record.created_at = datetime.now(timezone.utc)
        db.session.add(AIAnalysisHistory(student_id=current_user.id, module_name="careermap",
                                         analysis_type="resume", method="extractive",
                                         title=f"Resume analysis: {document.original_name}",
                                         document_id=document.id,
                                         result={"skills": sorted(parsed["skills"]), "sections": parsed["sections_found"]}))
        db.session.commit()
        added, updated = apply_resume_skills(current_user.id, parsed)
        msg = f"Found {len(parsed['skills'])} skills in your resume."
        if added:
            msg += f" Added {len(added)} new skills to your profile."
        if duplicate:
            msg += " (This file was already uploaded, so it was re-analysed.)"
        flash(msg, "success")
        return redirect(url_for("careermap.resume"))
    return render_template("careermap/resume.html", form=form, resume=latest_resume(current_user.id))


@bp.route("/skills", methods=["GET", "POST"])
@login_required
def skills():
    form = SkillForm()
    all_skills = Skill.query.order_by(Skill.category, Skill.skill_name).all()
    form.skill_id.choices = [(s.id, f"{s.skill_name} ({s.category.replace('_', ' ')})") for s in all_skills]
    if form.validate_on_submit():
        row = StudentSkill.query.filter_by(student_id=current_user.id, skill_id=form.skill_id.data).first()
        if row is None:
            row = StudentSkill(student_id=current_user.id, skill_id=form.skill_id.data)
            db.session.add(row)
        row.proficiency_level = form.level.data
        row.evidence_source = "manual"  # the student's own correction always wins
        row.evidence_text = "Set by you"
        db.session.commit()
        flash("Skill saved.", "success")
        return redirect(url_for("careermap.skills"))
    rows = (StudentSkill.query.filter_by(student_id=current_user.id).join(Skill)
            .order_by(Skill.category, Skill.skill_name).all())
    grouped = {}
    for r in rows:
        grouped.setdefault(r.skill.category, []).append(r)
    return render_template("careermap/skills.html", form=form, grouped=grouped, action_form=ActionForm())


@bp.route("/skills/<int:row_id>/delete", methods=["POST"])
@login_required
def delete_skill(row_id):
    if not ActionForm().validate_on_submit():
        abort(400)
    row = StudentSkill.query.filter_by(id=row_id, student_id=current_user.id).first_or_404()
    db.session.delete(row)
    db.session.commit()
    flash("Skill removed.", "success")
    return redirect(url_for("careermap.skills"))


@bp.route("/career/<int:career_id>")
@login_required
def career(career_id):
    c = CareerProfile.query.filter_by(id=career_id, is_active=True).first_or_404()
    gap = skill_gap(current_user.id, c)
    active = LearningRoadmap.query.filter_by(student_id=current_user.id, career_id=c.id, is_active=True).first()
    return render_template("careermap/career.html", career=c, gap=gap, roadmap=active, action_form=ActionForm(),
                           notes=academic_notes_for(current_user.id, c))


TIPS_SYSTEM = ("You are a friendly career mentor for an Indian engineering student. Use ONLY the facts given. "
               "Do not invent courses, companies or statistics. Simple English.")


@bp.route("/career/<int:career_id>/roadmap", methods=["POST"])
@login_required
@limiter.limit("10 per minute")
def make_roadmap(career_id):
    if not ActionForm().validate_on_submit():
        abort(400)
    c = CareerProfile.query.filter_by(id=career_id, is_active=True).first_or_404()
    roadmap = build_roadmap(current_user, c, academic_notes_for(current_user.id, c))
    method = "extractive"
    if llm.is_enabled():
        try:
            facts = {"career": c.career_name, "stages": roadmap.roadmap_data["stages"]}
            text = llm.generate(TIPS_SYSTEM, "Here is the student's personalised roadmap as JSON:\n"
                                f"{json.dumps(facts)}\n\nWrite 4 short, practical tips (one sentence each) "
                                "for following this roadmap over the next 3 months. Return them as plain lines.",
                                max_tokens=800)
            data = dict(roadmap.roadmap_data)
            data["llm_tips"] = [t.strip(" -•*\t") for t in text.splitlines() if t.strip()][:6]
            roadmap.roadmap_data = data
            method = "llm"
        except llm.LLMError as exc:
            log.warning("Roadmap tips failed: %s", exc)
    db.session.add(AIAnalysisHistory(student_id=current_user.id, module_name="careermap", analysis_type="roadmap",
                                     method=method, title=f"Roadmap: {c.career_name}",
                                     result={"roadmap_id": roadmap.id, "coverage": roadmap.roadmap_data["coverage_at_start"]}))
    db.session.commit()
    flash(f"Your personalised {c.career_name} roadmap is ready.", "success")
    return redirect(url_for("careermap.roadmap", roadmap_id=roadmap.id))


@bp.route("/roadmaps")
@login_required
def roadmaps():
    items = (LearningRoadmap.query.filter_by(student_id=current_user.id, is_active=True)
             .order_by(LearningRoadmap.created_at.desc()).all())
    return render_template("careermap/roadmaps.html", roadmaps=items)


@bp.route("/roadmaps/<int:roadmap_id>")
@login_required
def roadmap(roadmap_id):
    r = LearningRoadmap.query.filter_by(id=roadmap_id, student_id=current_user.id).first_or_404()
    stages = {}
    for t in r.tasks:
        stages.setdefault(t.stage, []).append(t)
    extra = {}
    for stage in r.roadmap_data["stages"]:
        for task in stage["tasks"]:
            if task.get("resource"):
                extra[task["task"][:255]] = task["resource"]
    return render_template("careermap/roadmap.html", roadmap=r, stages=stages, resources=extra, action_form=ActionForm())


@bp.route("/progress/<int:task_id>/toggle", methods=["POST"])
@login_required
def toggle_task(task_id):
    if not ActionForm().validate_on_submit():
        abort(400)
    task = LearningProgress.query.filter_by(id=task_id, student_id=current_user.id).first_or_404()
    task.completion_status = not task.completion_status
    task.completed_at = datetime.now(timezone.utc) if task.completion_status else None
    db.session.commit()
    roadmap = db.session.get(LearningRoadmap, task.roadmap_id)
    if request.headers.get("X-Requested-With") == "fetch":
        return jsonify(done=task.completion_status, progress=roadmap.progress_pct)
    return redirect(url_for("careermap.roadmap", roadmap_id=task.roadmap_id))
