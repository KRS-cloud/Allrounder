from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from ..extensions import db, limiter
from ..models import StudentProfile, User
from ..services.security import is_safe_next_url
from .forms import LoginForm, RegisterForm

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
