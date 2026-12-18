from datetime import date

from flask import Blueprint, Response, flash, redirect, render_template, url_for
from flask_login import current_user, login_required, logout_user

from ..auth.forms import ChangePasswordForm, DeleteAccountForm
from ..extensions import db, limiter
from ..services.account import delete_account, export_data
from ..services.profile_service import get_or_create_profile, profile_completeness
from ..modules.syllabus.catalog import BOARDS, STREAMS, get_track
from .forms import ProfileForm

bp = Blueprint("profile", __name__, url_prefix="/profile")


def _clean(text):
    text = (text or "").strip()
    return text or None


@bp.route("/")
@login_required
def view():
    profile = get_or_create_profile(current_user)
    from ..modules.syllabus.catalog import suggest_track

    return render_template("profile/view.html", profile=profile, syllabus=suggest_track(profile),
                           completeness=profile_completeness(profile))


@bp.route("/edit", methods=["GET", "POST"])
@login_required
def edit():
    # A student can only ever edit their own profile: there is no profile id in the URL.
    profile = get_or_create_profile(current_user)
    form = ProfileForm(obj=profile)
    if not form.is_submitted():
        form.name.data = current_user.name
        form.education_level.data = profile.education_level or "college"
        for name in ("board", "stream", "syllabus_track"):
            getattr(form, name).data = getattr(profile, name) or ""
    if form.validate_on_submit():
        current_user.name = form.name.data.strip()
        # Select values are checked here against the allowed lists (anything else is ignored).
        profile.education_level = "school" if form.education_level.data == "school" else "college"
        profile.college = _clean(form.college.data)
        if profile.education_level == "school":
            cls = form.class_level.data if isinstance(form.class_level.data, int) else None
            profile.board = form.board.data if form.board.data in BOARDS else None
            profile.class_level = cls if cls and 1 <= cls <= 12 else None
            profile.stream = form.stream.data if (form.stream.data in STREAMS and (profile.class_level or 0) >= 11) else None
        profile.syllabus_track = form.syllabus_track.data if get_track(form.syllabus_track.data or "") else None
        if not profile.syllabus_track and profile.education_level == "school" and profile.class_level:
            profile.syllabus_track = f"cbse-{profile.class_level}"
        profile.degree = _clean(form.degree.data)
        profile.branch = _clean(form.branch.data)
        profile.current_semester = form.current_semester.data
        profile.graduation_year = form.graduation_year.data
        interests = [i.strip() for i in (form.interests.data or "").split(",") if i.strip()]
        profile.interests = ", ".join(dict.fromkeys(interests)) or None
        db.session.commit()
        flash("Profile saved.", "success")
        return redirect(url_for("profile.view"))
    return render_template("profile/edit.html", form=form)


def _security_page(pw_form=None, del_form=None):
    return render_template("profile/security.html", pw_form=pw_form or ChangePasswordForm(prefix="pw"),
                           del_form=del_form or DeleteAccountForm(prefix="del"))


@bp.route("/security")
@login_required
def security():
    return _security_page()


@bp.route("/password", methods=["POST"])
@login_required
@limiter.limit("10 per hour")
def change_password():
    form = ChangePasswordForm(prefix="pw")
    if form.validate_on_submit():
        if not current_user.check_password(form.current.data):
            form.current.errors.append("Current password is wrong.")
        else:
            current_user.set_password(form.password.data)
            db.session.commit()
            flash("Password changed.", "success")
            return redirect(url_for("profile.security"))
    return _security_page(pw_form=form), 400


@bp.route("/export")
@login_required
@limiter.limit("10 per hour")
def export():
    """Download a copy of all your data (JSON). Only ever your own data."""
    name = f"edupath-my-data-{date.today().isoformat()}.json"
    return Response(export_data(current_user), mimetype="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{name}"',
                             "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@bp.route("/delete", methods=["POST"])
@login_required
@limiter.limit("5 per hour")
def delete():
    form = DeleteAccountForm(prefix="del")
    if form.validate_on_submit():
        if form.confirm_text.data.strip() != "DELETE":
            form.confirm_text.errors.append("Please type DELETE in capital letters.")
        elif not current_user.check_password(form.password.data):
            form.password.errors.append("Password is wrong.")
        elif current_user.is_admin:
            flash("Admin accounts cannot be deleted from the website.", "warning")
        else:
            user = current_user._get_current_object()
            logout_user()
            delete_account(user)
            flash("Your account and all your data were deleted.", "info")
            return redirect(url_for("auth.login"))
    return _security_page(del_form=form), 400
