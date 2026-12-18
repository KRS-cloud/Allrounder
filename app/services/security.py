"""Small shared security helpers."""
from functools import wraps
from urllib.parse import urlsplit

from flask import abort
from flask_login import current_user


def is_safe_next_url(target: str) -> bool:
    """Only allow redirects to paths on this site (stops open-redirect attacks)."""
    if not target:
        return False
    parts = urlsplit(target)
    return (not parts.scheme and not parts.netloc
            and target.startswith("/") and not target.startswith("//")
            and "\\" not in target)


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)
    return wrapped
