"""LLM provider choice (Gemini or Claude) without calling any real API."""
from types import SimpleNamespace

import pytest

from app.config import llm_settings
from app.services import llm


def test_no_key_means_no_llm():
    assert llm_settings({})[1] is False


def test_gemini_key_picks_gemini():
    provider, enabled, model = llm_settings({"GEMINI_API_KEY": "test-key"})
    assert (provider, enabled) == ("gemini", True)
    assert model.startswith("gemini-")


def test_anthropic_still_works():
    provider, enabled, model = llm_settings({"LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "k"})
    assert (provider, enabled) == ("anthropic", True)
    assert model.startswith("claude-")


def test_provider_without_its_key_is_off():
    assert llm_settings({"LLM_PROVIDER": "gemini", "ANTHROPIC_API_KEY": "k"})[1] is False


@pytest.fixture
def gemini_app(app):
    app.config.update(LLM_ENABLED=True, LLM_PROVIDER="gemini",
                      GEMINI_API_KEY="test-key", LLM_MODEL="gemini-test")
    with app.app_context():
        yield app


def _fake_client(response=None, error=None):
    def generate_content(**kwargs):
        if error:
            raise error
        return response

    return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))


def test_gemini_returns_text(gemini_app, monkeypatch):
    reply = SimpleNamespace(text=" Photosynthesis makes food. ", prompt_feedback=None)
    monkeypatch.setattr(llm, "_gemini_client", lambda: _fake_client(reply))
    assert llm.generate("system", "question") == "Photosynthesis makes food."


def test_gemini_rate_limit_gives_friendly_message(gemini_app, monkeypatch):
    from google.genai import errors

    err = errors.ClientError(429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "quota"}})
    monkeypatch.setattr(llm, "_gemini_client", lambda: _fake_client(error=err))
    with pytest.raises(llm.LLMError, match="free AI limit"):
        llm.generate("system", "question")


def test_gemini_blocked_prompt(gemini_app, monkeypatch):
    reply = SimpleNamespace(text=None, prompt_feedback=SimpleNamespace(block_reason="SAFETY"))
    monkeypatch.setattr(llm, "_gemini_client", lambda: _fake_client(reply))
    with pytest.raises(llm.LLMError, match="declined"):
        llm.generate("system", "question")
