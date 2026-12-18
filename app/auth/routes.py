from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from ..extensions import db, limiter
from ..models import StudentProfile, User
from ..services.security import is_safe_next_url
from ..services.mailer import send_email
from .forms import ForgotPasswordForm, LoginForm, RegisterForm, ResetPasswordForm

bp = Blueprint("auth", __name__, url_prefix="/auth")


@bp.route("/register", methods=["GET", "POST"])
@limiter.limit("20 per hour", methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    form = RegisterForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        if User.query.filter_by(email=email).first():
            form.email.errors.append("An account with this email already exists.")
        else:
            user = User(name=form.name.data.strip(), email=email)
            user.set_password(form.password.data)
            user.profile = StudentProfile()
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash("Welcome to EduPath AI! Start by completing your profile.", "success")
            return redirect(url_for("profile.edit"))
    return render_template("auth/register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute;50 per hour", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.strip().lower()).first()
        # Same message for wrong email or wrong password, so attackers can't tell which.
        if user is None or not user.check_password(form.password.data):
            flash("Invalid email or password.", "danger")
        elif user.is_disabled:
            flash("This account has been disabled. Please contact the administrator.", "danger")
        else:
            login_user(user, remember=form.remember.data)
            next_url = request.args.get("next")
            if is_safe_next_url(next_url):
                return redirect(next_url)
            return redirect(url_for("dashboard.index"))
    return render_template("auth/login.html", form=form)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    session.clear()  # also drops any unread messages, so the next person on this browser sees nothing private
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))


# ---------------- Password reset ----------------
# The link carries a signed, time-limited token. It also includes a piece of the current password
# hash, so the link stops working as soon as the password is changed (each link works only once).
def _serializer():
    from itsdangerous import URLSafeTimedSerializer

    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="password-reset")


def make_reset_token(user):
    return _serializer().dumps({"uid": user.id, "ph": user.password_hash[-16:]})


def user_from_reset_token(token):
    from itsdangerous import BadSignature, SignatureExpired

    try:
        data = _serializer().loads(token, max_age=current_app.config["PASSWORD_RESET_MAX_AGE"])
    except (BadSignature, SignatureExpired):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("uid"), int):
        return None
    user = db.session.get(User, data["uid"])
    if user is None or user.is_disabled or user.password_hash[-16:] != data.get("ph"):
        return None
    return user


@bp.route("/forgot", methods=["GET", "POST"])
@limiter.limit("5 per hour", methods=["POST"])
def forgot():
    if current_user.is_authenticated:
        return redirect(url_for("profile.security"))
    form = ForgotPasswordForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.strip().lower()).first()
        if user and not user.is_disabled:
            link = url_for("auth.reset", token=make_reset_token(user), _external=True)
            send_email(user.email, "Reset your EduPath AI password",
                       f"Hi {user.name},\n\nOpen this link to choose a new password (it works for 1 hour):\n{link}\n\n"
                       "If you did not ask for this, you can ignore this email. Your password stays the same.")
        # Same message whether or not the email exists, so nobody can test which emails have accounts.
        flash("If an account exists for that email, we have sent a password reset link. Check your inbox.", "info")
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot.html", form=form)


@bp.route("/reset/<token>", methods=["GET", "POST"])
@limiter.limit("10 per hour", methods=["POST"])
def reset(token):
    if current_user.is_authenticated:
        logout_user()
    user = user_from_reset_token(token)
    if user is None:
        flash("This reset link is invalid or has expired. Please ask for a new one.", "warning")
        return redirect(url_for("auth.forgot"))
    form = ResetPasswordForm()
    if form.validate_on_submit():
        user.set_password(form.password.data)
        db.session.commit()
        flash("Your password was changed. Please log in.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/reset.html", form=form)
