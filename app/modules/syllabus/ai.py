"""AI study material for a syllabus chapter.

The LLM writes from its own knowledge (there is no uploaded text here), so every result is
labelled "AI model" and the page reminds students to check with their textbook. Results are
validated, then saved in ChapterContent so the same chapter is not paid for twice."""
from sqlalchemy.exc import IntegrityError

from ...extensions import db
from ...models import ChapterContent
from ...services import llm
from ...services.visuals import FLOWCHART_JSON, MINDMAP_JSON, clean_flowchart, clean_mindmap
from ..documind.jsonutil import parse_llm_json

KINDS = {
    "summary": "Chapter summary",
    "important": "Important questions",
    "quiz": "MCQs and flashcards",
    "mindmap": "Mind map",
    "flowchart": "Flowchart",
}


def _system(audience):
    return (
        "You are a patient, accurate teacher for Indian students. "
        f"The student studies: {audience}. Match their level: short sentences and simple words for "
        "young children, exam-focused depth for higher classes and degree students. "
        "Follow the usual Indian syllabus (NCERT/CBSE for school, common university syllabus for degrees). "
        "Never invent facts; if something varies between boards or universities, say so. "
        "Reply with ONLY valid JSON, no other text."
    )


def _s(value, limit=600):
    return " ".join(str(value or "").split())[:limit]


def _str_list(values, limit, item_limit=400):
    return [_s(v, item_limit) for v in (values or []) if isinstance(v, (str, int, float)) and _s(v)][:limit]


def _summary(ctx):
    prompt = (f"Chapter: {ctx['chapter']} (subject: {ctx['subject']}).\n"
              "Write a study summary. JSON shape: "
              '{"overview": "4-6 sentence simple overview", "key_points": ["..."], '
              '"key_terms": [{"term": "...", "meaning": "..."}], "formulas": ["formula or rule, if any"], '
              '"examples": ["real-life example"], "remember": ["exam tip or common mistake"]}')
    d = parse_llm_json(llm.generate(_system(ctx["audience"]), prompt, max_tokens=6000))
    if not isinstance(d, dict) or not _s(d.get("overview")):
        raise ValueError("No overview returned")
    return {
        "overview": _s(d["overview"], 2000),
        "key_points": _str_list(d.get("key_points"), 15),
        "key_terms": [{"term": _s(t.get("term"), 80), "meaning": _s(t.get("meaning"), 300)}
                      for t in d.get("key_terms") or [] if isinstance(t, dict) and _s(t.get("term"))][:15],
        "formulas": _str_list(d.get("formulas"), 15, 200),
        "examples": _str_list(d.get("examples"), 6),
        "remember": _str_list(d.get("remember"), 8),
    }


def _qa_list(values, limit):
    out = []
    for v in values or []:
        if isinstance(v, str) and _s(v):
            out.append({"q": _s(v, 400), "hint": ""})
        elif isinstance(v, dict) and _s(v.get("q")):
            out.append({"q": _s(v["q"], 400), "hint": _s(v.get("hint"), 600)})
    return out[:limit]


def _important(ctx):
    prompt = (f"Chapter: {ctx['chapter']} (subject: {ctx['subject']}).\n"
              "List the questions most likely to come in exams for this chapter, with a short answer hint for each. "
              'JSON shape: {"very_short": [{"q": "...", "hint": "..."}], "short": [{"q": "...", "hint": "..."}], '
              '"long": [{"q": "...", "hint": "key points to cover"}], "tips": ["how to score well"]}. '
              "Give 5 very short, 5 short and 3 long questions.")
    d = parse_llm_json(llm.generate(_system(ctx["audience"]), prompt, max_tokens=6000))
    if not isinstance(d, dict):
        raise ValueError("Not an object")
    result = {"very_short": _qa_list(d.get("very_short"), 8), "short": _qa_list(d.get("short"), 8),
              "long": _qa_list(d.get("long"), 5), "tips": _str_list(d.get("tips"), 6)}
    if not (result["very_short"] or result["short"] or result["long"]):
        raise ValueError("No questions returned")
    return result


def _quiz(ctx):
    prompt = (f"Chapter: {ctx['chapter']} (subject: {ctx['subject']}).\n"
              "Write 8 multiple-choice questions, 5 short-answer questions, 3 long-answer questions and "
              "10 flashcards. JSON shape: "
              '{"mcqs": [{"question": "...", "options": ["A", "B", "C", "D"], "answer_index": 0, '
              '"explanation": "why"}], "short_questions": ["..."], "long_questions": ["..."], '
              '"flashcards": [{"front": "term or question", "back": "answer"}]}')
    d = parse_llm_json(llm.generate(_system(ctx["audience"]), prompt, max_tokens=8000))
    mcqs = []
    for q in (d.get("mcqs") or []) if isinstance(d, dict) else []:
        if not isinstance(q, dict):
            continue
        opts, idx = q.get("options"), q.get("answer_index")
        if (isinstance(opts, list) and len(opts) == 4 and all(isinstance(o, str) for o in opts)
                and isinstance(idx, int) and 0 <= idx < 4 and _s(q.get("question"))):
            mcqs.append({"question": _s(q["question"], 500), "options": [_s(o, 200) for o in opts],
                         "answer_index": idx, "explanation": _s(q.get("explanation"), 500), "page": None})
    if not mcqs:
        raise ValueError("No valid MCQs returned")
    return {
        "mcqs": mcqs[:10],
        "short_questions": _str_list(d.get("short_questions"), 8),
        "long_questions": _str_list(d.get("long_questions"), 5),
        "flashcards": [{"front": _s(f.get("front"), 200), "back": _s(f.get("back"), 500), "page": None}
                       for f in d.get("flashcards") or [] if isinstance(f, dict) and _s(f.get("front"))][:15],
    }


def _mindmap(ctx):
    prompt = (f"Chapter: {ctx['chapter']} (subject: {ctx['subject']}).\n"
              "Make a mind map of this chapter: the chapter as the centre, 4-7 main ideas as branches, "
              f"2-5 short points under each. JSON shape: {MINDMAP_JSON}")
    return clean_mindmap(parse_llm_json(llm.generate(_system(ctx["audience"]), prompt, max_tokens=4000)),
                         ctx["chapter"])


def _flowchart(ctx):
    prompt = (f"Chapter: {ctx['chapter']} (subject: {ctx['subject']}).\n"
              "Pick the most important process, method or sequence in this chapter (for example how to solve "
              "a type of problem, a biological process, or the order of historical events) and show it as "
              f"5-10 steps in order. JSON shape: {FLOWCHART_JSON}")
    return clean_flowchart(parse_llm_json(llm.generate(_system(ctx["audience"]), prompt, max_tokens=4000)),
                           ctx["chapter"])


BUILDERS = {"summary": _summary, "important": _important, "quiz": _quiz, "mindmap": _mindmap,
            "flowchart": _flowchart}


def saved(key):
    return {c.kind: c for c in ChapterContent.query.filter_by(chapter_key=key).all()}


def generate(key, kind, ctx, refresh=False):
    """Return the ChapterContent for this chapter and kind, calling the LLM only when needed.
    Raises llm.LLMError or ValueError (both have messages that are safe to show)."""
    if kind not in BUILDERS:
        raise ValueError("Unknown study tool.")
    existing = ChapterContent.query.filter_by(chapter_key=key, kind=kind).first()
    if existing and not refresh:
        return existing
    if not llm.is_enabled():
        raise llm.LLMError("AI is not switched on for this app yet (no ANTHROPIC_API_KEY).")
    result = BUILDERS[kind](ctx)
    if existing:
        existing.result, existing.method = result, "llm"
    else:
        existing = ChapterContent(chapter_key=key, kind=kind, method="llm", result=result)
        db.session.add(existing)
    try:
        db.session.commit()
    except IntegrityError:  # another student saved the same chapter at the same moment
        db.session.rollback()
        existing = ChapterContent.query.filter_by(chapter_key=key, kind=kind).first()
    return existing
