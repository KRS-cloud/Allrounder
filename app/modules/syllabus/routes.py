"""Syllabus pages: pick a board/class or degree, see subjects and chapters, open AI study tools."""
import logging

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ...extensions import db, limiter
from ...services import llm
from ...services.profile_service import get_or_create_profile
from ...services.visuals import mindmap_from_outline
from ..documind.forms import ActionForm
from . import ai, catalog

bp = Blueprint("syllabus", __name__, url_prefix="/syllabus")
log = logging.getLogger(__name__)


def _track_or_404(track_id):
    track = catalog.get_track(track_id)
    if track is None:
        abort(404)
    return track


def _chapter_or_404(track_id, slug, number):
    track = _track_or_404(track_id)
    subject = catalog.get_subject(track, slug)
    if subject is None or not 1 <= number <= len(subject["chapters"]):
        abort(404)
    return track, subject, subject["chapters"][number - 1]


@bp.route("/")
@login_required
def index():
    profile = get_or_create_profile(current_user)
    return render_template("syllabus/index.html", mine=catalog.suggest_track(profile), profile=profile,
                           school=catalog.school_tracks(), college=catalog.college_tracks(), note=catalog.note())


@bp.route("/<track_id>")
@login_required
def track(track_id):
    track = _track_or_404(track_id)
    profile = get_or_create_profile(current_user)
    subjects = catalog.subjects_for(track, profile if track["level"] == "school" else None)
    semesters = sorted({s.get("semester") for s in subjects if s.get("semester")})
    mine = catalog.suggest_track(profile)
    return render_template("syllabus/track.html", track=track, subjects=subjects, semesters=semesters,
                           is_mine=bool(mine and mine["id"] == track["id"]), profile=profile,
                           action_form=ActionForm(), note=catalog.note())


@bp.route("/<track_id>/choose", methods=["POST"])
@login_required
def choose(track_id):
    if not ActionForm().validate_on_submit():
        abort(400)
    track = _track_or_404(track_id)
    profile = get_or_create_profile(current_user)
    profile.syllabus_track = track["id"]
    profile.education_level = track["level"]
    if track["level"] == "school":
        profile.class_level = track.get("class_level")
        profile.board = profile.board or track.get("board")
    db.session.commit()
    flash(f"{track['name']} is now your syllabus.", "success")
    return redirect(url_for("syllabus.track", track_id=track["id"]))


@bp.route("/<track_id>/<slug>")
@login_required
def subject(track_id, slug):
    track = _track_or_404(track_id)
    subject = catalog.get_subject(track, slug)
    if subject is None:
        abort(404)
    # Rule-based overview mind map: the subject in the centre, chapters grouped in fours.
    chapters = subject["chapters"]
    groups = [(f"Chapters {i + 1}-{min(i + 4, len(chapters))}", chapters[i:i + 4]) for i in range(0, len(chapters), 4)]
    overview = mindmap_from_outline(subject["name"], groups)
    return render_template("syllabus/subject.html", track=track, subject=subject, overview=overview)


def _context(track, subject, chapter):
    profile = get_or_create_profile(current_user)
    audience = track["name"]
    if track["level"] == "school" and profile.board and profile.board != track.get("board"):
        audience += f" (student's board: {profile.board})"
    return {"audience": audience, "subject": subject["name"], "chapter": chapter}


@bp.route("/<track_id>/<slug>/<int:number>")
@login_required
def chapter(track_id, slug, number):
    track, subject, chapter = _chapter_or_404(track_id, slug, number)
    key = catalog.chapter_key(track, subject, number)
    return render_template("syllabus/chapter.html", track=track, subject=subject, chapter=chapter, number=number,
                           saved=ai.saved(key), kinds=ai.KINDS, action_form=ActionForm(),
                           llm_enabled=llm.is_enabled(), active=request.args.get("tab", "summary"))


@bp.route("/<track_id>/<slug>/<int:number>/<kind>", methods=["POST"])
@login_required
@limiter.limit("10 per minute")
def generate(track_id, slug, number, kind):
    if not ActionForm().validate_on_submit():
        abort(400)
    if kind not in ai.KINDS:
        abort(404)
    track, subject, chapter = _chapter_or_404(track_id, slug, number)
    key = catalog.chapter_key(track, subject, number)
    back = url_for("syllabus.chapter", track_id=track["id"], slug=subject["slug"], number=number, tab=kind)
    if not llm.is_enabled():
        flash("AI is not switched on yet. Add GEMINI_API_KEY (and LLM_PROVIDER=gemini) to the .env file, "
              "then stop and start the app again.", "warning")
        return redirect(back)
    refresh = request.form.get("refresh") == "1"
    try:
        ai.generate(key, kind, _context(track, subject, chapter), refresh=refresh)
    except (llm.LLMError, ValueError) as exc:
        log.warning("Chapter %s %s failed: %s", key, kind, exc)
        message = str(exc) if isinstance(exc, llm.LLMError) else "the AI answer was incomplete. Please try again."
        flash(f"Could not make the {ai.KINDS[kind].lower()}: {message}", "warning")
    return redirect(back)
