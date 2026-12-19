"""App settings. All secrets come from environment variables (.env file).

Works with PostgreSQL (recommended) or SQLite (easy local setup):
  DATABASE_URL=postgresql://user:password@localhost:5432/edupath
  DATABASE_URL=sqlite:///edupath.db
"""
import os

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


DEFAULT_LLM_MODELS = {"anthropic": "claude-opus-5-5", "gemini": "gemini-3.8-flash"}


def llm_settings(env):
    """Return (provider, enabled, model) from environment variables."""
    keys = {"anthropic": env.get("ANTHROPIC_API_KEY", ""), "gemini": env.get("GEMINI_API_KEY", "")}
    provider = (env.get("LLM_PROVIDER") or "").strip().lower()
    if not provider:
        provider = "anthropic" if keys["anthropic"] else "gemini" if keys["gemini"] else ""
    enabled = _bool_from(env.get("LLM_ENABLED"), True) and bool(keys.get(provider))
    model = env.get("LLM_MODEL") or DEFAULT_LLM_MODELS.get(provider, "")
    return provider, enabled, model


def _bool_from(value, default):
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL")
    if SQLALCHEMY_DATABASE_URI and SQLALCHEMY_DATABASE_URI.startswith("postgres://"):
        # Some hosts give "postgres://"; SQLAlchemy needs "postgresql://" (uses psycopg 3).
        SQLALCHEMY_DATABASE_URI = "postgresql://" + SQLALCHEMY_DATABASE_URI[len("postgres://"):]
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Session cookie safety
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"

    WTF_CSRF_ENABLED = True

    # ---------- File uploads (DocuMind AI) ----------
    # Hard limit on one request. Bigger uploads get a friendly 413 page.
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024
    # Files are kept OUTSIDE the static folder, so they can never be opened by URL directly.
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", os.path.join(BASE_DIR, "instance", "uploads"))
    EMBEDDINGS_FOLDER = os.environ.get("EMBEDDINGS_FOLDER", os.path.join(BASE_DIR, "instance", "embeddings"))
    ALLOWED_EXTENSIONS = {"pdf", "docx", "pptx", "txt"}
    MAX_DOCUMENTS_PER_STUDENT = int(os.environ.get("MAX_DOCUMENTS_PER_STUDENT", 100))
    MAX_STORAGE_PER_STUDENT = int(os.environ.get("MAX_STORAGE_MB_PER_STUDENT", 200)) * 1024 * 1024
    MAX_PDF_PAGES = 500
    MAX_EXTRACTED_CHARS = 1_000_000

    # ---------- Retrieval ----------
    # "tfidf" works everywhere with no downloads.
    # "sentence-transformers" gives better meaning-based search; needs
    #   pip install sentence-transformers  (downloads a ~90 MB model the first time).
    EMBEDDING_BACKEND = os.environ.get("EMBEDDING_BACKEND", "tfidf")
    EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
    # Minimum similarity for a passage to count as evidence. Below this the app says
    # "not found in your documents" instead of guessing.
    MIN_RELEVANCE_TFIDF = float(os.environ.get("MIN_RELEVANCE_TFIDF", 0.10))
    MIN_RELEVANCE_DENSE = float(os.environ.get("MIN_RELEVANCE_DENSE", 0.35))

    # ---------- LLM (optional) ----------
    # Without a key the app still works using extractive (non-LLM) methods,
    # and every result is labelled with the method that produced it.
    # LLM_PROVIDER picks the AI service: "gemini" (Google, has a free tier) or
    # "anthropic" (Claude). If it is not set, the app uses whichever key is present.
    ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
    LLM_PROVIDER, LLM_ENABLED, LLM_MODEL = llm_settings(os.environ)
    LLM_EFFORT = os.environ.get("LLM_EFFORT", "low")  # Claude only

    # ---------- Email (password reset) ----------
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 587))
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_USE_TLS = _bool("MAIL_USE_TLS", True)
    MAIL_FROM = os.environ.get("MAIL_FROM", "")
    PASSWORD_RESET_MAX_AGE = 3600  # reset links work for 1 hour

    # ---------- Rate limiting ----------
    RATELIMIT_ENABLED = True
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True


class DevelopmentConfig(Config):
    DEBUG = True
    # No DATABASE_URL? Use a local SQLite file so the app starts without PostgreSQL.
    SQLALCHEMY_DATABASE_URI = Config.SQLALCHEMY_DATABASE_URI or "sqlite:///edupath.db"


class ProductionConfig(Config):
    DEBUG = False
    BEHIND_PROXY = _bool("BEHIND_PROXY", True)
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True


class TestingConfig(Config):
    TESTING = True
    SECRET_KEY = "test-only-secret-key"
    # Uses in-memory SQLite unless TEST_DATABASE_URL points to PostgreSQL.
    SQLALCHEMY_DATABASE_URI = os.environ.get("TEST_DATABASE_URL") or "sqlite://"
    WTF_CSRF_ENABLED = False  # forms are posted directly in tests
    RATELIMIT_ENABLED = False
    LLM_ENABLED = False


CONFIGS = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}
