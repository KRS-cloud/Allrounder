"""Optional connection to a Large Language Model: Google Gemini or Claude (Anthropic).

IMPORTANT difference (for the project report):
- The ML models in EduPredict are trained by us on a dataset and evaluated with metrics.
- An LLM is a large pre-trained model that we only *call* through an API. We do not
  train it. We control it with instructions and by giving it the student's own passages,
  and we label every LLM result so the student knows where it came from.

LLM_PROVIDER chooses the service ("gemini" or "anthropic"). The key is read from
GEMINI_API_KEY or ANTHROPIC_API_KEY. It is never sent to the browser. If no key is
set, is_enabled() is False and every feature uses its non-LLM (extractive) method.
"""
import logging

from flask import current_app

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """Message is safe to show to the student."""


def is_enabled() -> bool:
    return bool(current_app.config.get("LLM_ENABLED"))


def provider() -> str:
    return current_app.config.get("LLM_PROVIDER") or ""


def _client():
    import anthropic

    return anthropic.Anthropic(
        api_key=current_app.config.get("ANTHROPIC_API_KEY") or None, timeout=120.0, max_retries=2
    )


def _gemini_client():
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise LLMError(
            "The Gemini library is not installed. Run: pip install -r requirements.txt, then restart the app."
        ) from exc

    return genai.Client(
        api_key=current_app.config["GEMINI_API_KEY"],
        http_options=types.HttpOptions(timeout=120_000),  # milliseconds
    )


def generate(system: str, prompt: str, max_tokens: int = 4000) -> str:
    """Send one request and return the text of the reply."""
    if not is_enabled():
        raise LLMError("No AI model is configured.")
    if provider() == "gemini":
        return _generate_gemini(system, prompt, max_tokens)
    return _generate_anthropic(system, prompt, max_tokens)


def _gemini_config(types, system, max_tokens, thinking=True):
    options = {
        "system_instruction": system,
        # Gemini counts its hidden "thinking" inside the output limit, so leave extra room
        # or long JSON answers get cut off.
        "max_output_tokens": max_tokens + 8000,
    }
    if thinking:
        options["thinking_config"] = types.ThinkingConfig(thinking_level="LOW")
    return types.GenerateContentConfig(**options)


def _generate_gemini(system: str, prompt: str, max_tokens: int) -> str:
    client = _gemini_client()
    from google.genai import errors, types

    model = current_app.config["LLM_MODEL"]
    try:
        try:
            response = client.models.generate_content(
                model=model, contents=prompt, config=_gemini_config(types, system, max_tokens)
            )
        except errors.ClientError as exc:
            # Older Gemini models do not accept thinking_level: try once without it.
            if exc.code != 400 or "think" not in str(exc).lower():
                raise
            response = client.models.generate_content(
                model=model, contents=prompt, config=_gemini_config(types, system, max_tokens, thinking=False)
            )
    except errors.ClientError as exc:
        if exc.code in (401, 403) or "API_KEY" in str(exc.status or ""):
            raise LLMError("The AI model key is invalid. Check GEMINI_API_KEY.") from exc
        if exc.code == 429:
            raise LLMError(
                "The free AI limit is used up for now. Please try again in a minute."
            ) from exc
        if exc.code == 404:
            raise LLMError("This Gemini model was not found. Check LLM_MODEL in .env.") from exc
        log.warning("Gemini API error %s: %s", exc.code, exc.status)
        raise LLMError("The AI model returned an error. Please try again later.") from exc
    except errors.APIError as exc:
        log.warning("Gemini API error %s: %s", exc.code, exc.status)
        raise LLMError("The AI model returned an error. Please try again later.") from exc
    except Exception as exc:  # network problems (timeouts, no internet)
        log.warning("Gemini request failed: %s", type(exc).__name__)
        raise LLMError("Could not reach the AI model. Check the internet connection.") from exc

    feedback = getattr(response, "prompt_feedback", None)
    if feedback is not None and getattr(feedback, "block_reason", None):
        raise LLMError("The AI model declined this request.")
    try:
        text = (response.text or "").strip()
    except ValueError:
        text = ""
    if not text:
        raise LLMError("The AI model returned an empty answer.")
    return text


def _generate_anthropic(system: str, prompt: str, max_tokens: int) -> str:
    import anthropic

    try:
        response = _client().beta.messages.create(
            model=current_app.config["LLM_MODEL"],
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": current_app.config["LLM_EFFORT"]},
            # If the main model declines for a safety reason, the API retries on a
            # suitable fallback model in the same call.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError as exc:
        raise LLMError("The AI model key is invalid. Check ANTHROPIC_API_KEY.") from exc
    except anthropic.RateLimitError as exc:
        raise LLMError("The AI model is busy right now. Please try again in a minute.") from exc
    except anthropic.APIConnectionError as exc:
        raise LLMError("Could not reach the AI model. Check the internet connection.") from exc
    except anthropic.APIStatusError as exc:
        log.warning("LLM API error %s: %s", exc.status_code, exc.message)
        raise LLMError("The AI model returned an error. Please try again later.") from exc

    if response.stop_reason == "refusal":
        raise LLMError("The AI model declined this request.")
    text = "".join(block.text for block in response.content if block.type == "text").strip()
    if not text:
        raise LLMError("The AI model returned an empty answer.")
    return text
