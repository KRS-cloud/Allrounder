"""Optional connection to a Large Language Model (Claude, by Anthropic).

IMPORTANT difference (for the project report):
- The ML models in EduPredict are trained by us on a dataset and evaluated with metrics.
- An LLM is a large pre-trained model that we only *call* through an API. We do not
  train it. We control it with instructions and by giving it the student's own passages,
  and we label every LLM result so the student knows where it came from.

The API key is read from the ANTHROPIC_API_KEY environment variable. It is never
sent to the browser. If no key is set, is_enabled() is False and every feature
uses its non-LLM (extractive) method instead.
"""
import logging

from flask import current_app

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """Message is safe to show to the student."""


def is_enabled() -> bool:
    return bool(current_app.config.get("LLM_ENABLED"))


def _client():
    import anthropic

    return anthropic.Anthropic(timeout=120.0, max_retries=2)


def generate(system: str, prompt: str, max_tokens: int = 4000) -> str:
    """Send one request and return the text of the reply."""
    if not is_enabled():
        raise LLMError("No AI model is configured.")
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
