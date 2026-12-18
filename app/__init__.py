"""EduPath AI application factory."""
import os
import secrets

from flask import Flask, g, render_template
from flask_login import current_user, logout_user

from .config import CONFIGS
from .extensions import csrf, db, limiter, login_manager, migrate


def create_app(config_name=None):
    config_name = config_name or os.environ.get("FLASK_ENV", "development")
    app = Flask(__name__)
    app.config.from_object(CONFIGS.get(config_name, CONFIGS["development"]))

    # Fail early and clearly if required settings are missing.
    for key in ("SECRET_KEY", "SQLALCHEMY_DATABASE_URI"):
        if not app.config.get(key):
            raise RuntimeError(
                f"{key} is not set. Copy .env.example to .env and fill it in."
            )

    if app.config.get("BEHIND_PROXY"):
        # On Render (and similar hosts) the app sits behind one proxy. This makes HTTPS detection and
        # the rate limiter's client IP correct.
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    from . import models  # noqa: F401  (registers models with SQLAlchemy)
    from .admin.routes import bp as admin_bp
    from .auth.routes import bp as auth_bp
    from .dashboard.routes import bp as dashboard_bp
    from .modules.careermap.routes import bp as careermap_bp
    from .modules.doubts.routes import bp as doubts_bp
    from .modules.documind.routes import bp as documind_bp
    from .modules.edupredict.routes import bp as edupredict_bp
    from .modules.planner.routes import bp as planner_bp
    from .modules.syllabus.routes import bp as syllabus_bp
    from .profile.routes import bp as profile_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(documind_bp)
    app.register_blueprint(edupredict_bp)
    app.register_blueprint(careermap_bp)
    app.register_blueprint(syllabus_bp)
    app.register_blueprint(doubts_bp)
    app.register_blueprint(planner_bp)
    app.register_blueprint(admin_bp)

    _register_error_pages(app)
    _register_cli(app)
    _register_nav(app)
    _register_security_headers(app)
    return app


def _register_error_pages(app):
    @app.errorhandler(403)
    def forbidden(_e):
        return render_template("errors/error.html", code=403,
                               message="You do not have permission to view this page."), 403

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("errors/error.html", code=404,
                               message="The page you are looking for does not exist."), 404

    @app.errorhandler(413)
    def too_large(_e):
        return render_template("errors/error.html", code=413,
                               message="The file is too large. The limit is 10 MB."), 413

    @app.errorhandler(429)
    def too_many(_e):
        return render_template("errors/error.html", code=429,
                               message="Too many requests. Please wait a minute and try again."), 429

    @app.errorhandler(500)
    def server_error(_e):
        db.session.rollback()
        return render_template("errors/error.html", code=500,
                               message="Something went wrong on our side. Please try again."), 500


def _register_security_headers(app):
    @app.before_request
    def _security_checks():
        g.csp_nonce = secrets.token_urlsafe(16)
        # A user disabled by an admin is logged out on their next request.
        if current_user.is_authenticated and getattr(current_user, "is_disabled", False):
            logout_user()

    @app.context_processor
    def _nonce():
        return {"csp_nonce": g.get("csp_nonce", "")}

    @app.after_request
    def set_headers(response):
        # Content Security Policy: scripts only from this site (plus our own inline scripts with a nonce).
        response.headers.setdefault(
            "Content-Security-Policy",
            f"default-src 'self'; script-src 'self' 'nonce-{g.get('csp_nonce', '')}'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; "
            "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response


def _register_cli(app):
    import click

    @app.cli.command("create-admin")
    @click.option("--name", prompt=True)
    @click.option("--email", prompt=True)
    @click.password_option()
    def create_admin(name, email, password):
        """Create an administrator account (admins are never created from the website)."""
        from .models import User
        from .models.user import ROLE_ADMIN

        email = email.strip().lower()
        if User.query.filter_by(email=email).first():
            raise click.ClickException("A user with this email already exists.")
        if len(password) < 8:
            raise click.ClickException("Password must be at least 8 characters.")
        user = User(name=name.strip(), email=email, role=ROLE_ADMIN)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f"Admin {email} created.")


def _register_nav(app):
    """Sidebar items. A module adds itself here when it is built."""
    items = [
        ("dashboard.index", "grid-1x2", "Dashboard"),
        ("dashboard.report", "clipboard-data", "Development report"),
        ("profile.view", "person-circle", "My Profile"),
        ("syllabus.index", "journal-bookmark", "Syllabus"),
        ("doubts.index", "question-circle", "Doubt solver"),
        ("planner.index", "calendar2-week", "Study planner"),
        ("documind.index", "file-earmark-text", "Document Intelligence"),
        ("documind.ask", "chat-square-quote", "Ask my documents"),
        ("edupredict.index", "graph-up", "Academic Analysis"),
        ("edupredict.records", "journal-plus", "My marks"),
        ("careermap.index", "compass", "Career Intelligence"),
        ("careermap.resume", "file-earmark-person", "Resume & skills"),
        ("careermap.roadmaps", "signpost-split", "My Roadmap"),
    ]

    @app.context_processor
    def nav():
        return {"nav_items": items}
