"""Read JSON that an LLM returned (it sometimes wraps it in ```json fences)."""
import json
import re


def parse_llm_json(text: str):
    text = (text or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    start = min([i for i in (text.find("{"), text.find("[")) if i != -1], default=-1)
    if start > 0:
        text = text[start:]
    return json.loads(text)
