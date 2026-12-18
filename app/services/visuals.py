"""Mind maps and flowcharts: one simple shape, drawn with plain HTML and CSS (no extra JavaScript).

mind map:  {"title": str, "branches": [{"title": str, "children": [str, ...]}, ...]}
flowchart: {"title": str, "steps": [{"title": str, "detail": str}, ...]}

Everything an LLM returns goes through clean_*() first, so a broken or oversized answer
can never break the page. Templates escape all text (Jinja autoescape)."""

MAX_BRANCHES = 8
MAX_CHILDREN = 6
MAX_STEPS = 12


def _text(value, limit):
    return " ".join(str(value or "").split())[:limit]


def clean_mindmap(data, fallback_title=""):
    if not isinstance(data, dict):
        raise ValueError("Mind map is not an object")
    branches = []
    for b in data.get("branches") or []:
        if not isinstance(b, dict) or not _text(b.get("title"), 80):
            continue
        children = [_text(c, 120) for c in (b.get("children") or []) if _text(c, 120)][:MAX_CHILDREN]
        branches.append({"title": _text(b["title"], 80), "children": children})
        if len(branches) >= MAX_BRANCHES:
            break
    if len(branches) < 2:
        raise ValueError("Mind map has too few branches")
    return {"title": _text(data.get("title"), 100) or fallback_title, "branches": branches}


def clean_flowchart(data, fallback_title=""):
    if not isinstance(data, dict):
        raise ValueError("Flowchart is not an object")
    steps = []
    for s in data.get("steps") or []:
        if isinstance(s, str):
            s = {"title": s}
        if not isinstance(s, dict) or not _text(s.get("title"), 100):
            continue
        steps.append({"title": _text(s["title"], 100), "detail": _text(s.get("detail"), 240)})
        if len(steps) >= MAX_STEPS:
            break
    if len(steps) < 2:
        raise ValueError("Flowchart has too few steps")
    return {"title": _text(data.get("title"), 100) or fallback_title, "steps": steps}


def mindmap_from_outline(title, items):
    """Rule-based mind map from a list of (branch, [children]) pairs. No LLM needed."""
    branches = [{"title": _text(b, 80), "children": [_text(c, 120) for c in kids][:MAX_CHILDREN]}
                for b, kids in items if _text(b, 80)][:MAX_BRANCHES]
    return {"title": _text(title, 100), "branches": branches}


MINDMAP_JSON = ('{"title": "central topic", "branches": [{"title": "main idea", '
                '"children": ["short point", "short point"]}]}')
FLOWCHART_JSON = ('{"title": "process name", "steps": [{"title": "step", '
                  '"detail": "one short sentence"}]}')
