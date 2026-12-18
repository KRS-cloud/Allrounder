"""Sending email (used for password reset links). Uses Python's built-in smtplib, so no extra package.

Settings (in .env): MAIL_SERVER, MAIL_PORT (587), MAIL_USERNAME, MAIL_PASSWORD, MAIL_USE_TLS (true), MAIL_FROM.
If MAIL_SERVER is empty, nothing is sent. In development the message is written to the server log
instead, so you can test the reset flow on your own computer."""
import logging
import smtplib
from email.message import EmailMessage

from flask import current_app

log = logging.getLogger(__name__)


def is_configured():
    return bool(current_app.config.get("MAIL_SERVER"))


def send_email(to, subject, body):
    """Return True if the email was handed to the mail server."""
    cfg = current_app.config
    if not is_configured():
        if cfg.get("DEBUG") or cfg.get("TESTING"):
            log.warning("Email not configured. Would send to %s: %s\n%s", to, subject, body)
        else:
            log.warning("Email not configured (MAIL_SERVER is empty), so a message to a user was not sent.")
        return False
    msg = EmailMessage()
    msg["From"] = cfg.get("MAIL_FROM") or cfg.get("MAIL_USERNAME")
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(cfg["MAIL_SERVER"], cfg.get("MAIL_PORT", 587), timeout=20) as smtp:
            if cfg.get("MAIL_USE_TLS", True):
                smtp.starttls()
            if cfg.get("MAIL_USERNAME"):
                smtp.login(cfg["MAIL_USERNAME"], cfg.get("MAIL_PASSWORD") or "")
            smtp.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError) as exc:
        log.error("Could not send email: %s", exc)
        return False
