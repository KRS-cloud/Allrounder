"""Simple, explainable NLP helpers: sentence splitting, keywords and document type."""
import re
from collections import Counter

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

EXTRA_STOP = {"also", "using", "used", "use", "example", "fig", "figure", "page", "slide",
              "chapter", "unit", "et", "al", "eg", "ie", "etc", "may", "can", "will", "one", "two"}
STOP_WORDS = list(ENGLISH_STOP_WORDS | EXTRA_STOP)

_ABBREV = r"(?<!\be\.g)(?<!\bi\.e)(?<!\betc)(?<!\bvs)(?<!\bDr)(?<!\bMr)(?<!\bMs)(?<!\bFig)"
_SENT_SPLIT = re.compile(_ABBREV + r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")


def split_sentences(text: str) -> list[str]:
    sentences = []
    for part in _SENT_SPLIT.split(text or ""):
        part = part.strip()
        if len(part.split()) >= 4:
            sentences.append(part)
    return sentences


def word_count(text: str) -> int:
    return len(re.findall(r"\b\w+\b", text or ""))


def extract_keywords(passages: list[str], top_n: int = 25) -> list[dict]:
    """Top terms by TF-IDF across the document's passages (1-3 word phrases)."""
    passages = [p for p in passages if p.strip()]
    if not passages:
        return []
    vec = TfidfVectorizer(stop_words=STOP_WORDS, ngram_range=(1, 3), max_features=5000,
                          token_pattern=r"(?u)\b[A-Za-z][A-Za-z0-9+#-]{2,}\b", sublinear_tf=True)
    try:
        matrix = vec.fit_transform(passages)
    except ValueError:  # only stop words
        return []
    scores = matrix.sum(axis=0).A1
    terms = vec.get_feature_names_out()
    ranked = sorted(zip(terms, scores), key=lambda x: x[1], reverse=True)
    picked = []
    for term, score in ranked:
        # skip a phrase if it is just a part of an already picked longer/shorter phrase
        if any(term in p["term"] or p["term"] in term for p in picked):
            continue
        picked.append({"term": term, "score": round(float(score), 3)})
        if len(picked) >= top_n:
            break
    return picked


# Rule-based document type detection. Each rule lists signal words; the type with
# the most distinct signals wins. The matched words are shown to the student, so the
# decision is explainable (no black box).
TYPE_RULES = {
    "resume": ["curriculum vitae", "resume", "work experience", "experience", "education",
               "skills", "projects", "certifications", "linkedin", "github", "objective", "internship"],
    "marksheet": ["marksheet", "grade card", "statement of marks", "sgpa", "cgpa", "seat no",
                  "enrollment", "result", "credits earned", "grade points", "total marks"],
    "question_paper": ["question paper", "attempt any", "answer any", "max. marks", "maximum marks",
                       "time:", "q.1", "q1", "instructions to candidates", "marks]"],
    "syllabus": ["syllabus", "course outcomes", "course objectives", "unit i", "unit 1",
                 "teaching scheme", "examination scheme", "credits", "reference books", "prerequisite"],
    "lecture_slides": [],
    "notes": [],
}
TYPE_LABELS = {
    "resume": "Resume", "marksheet": "Marksheet", "question_paper": "Question paper",
    "syllabus": "Syllabus", "lecture_slides": "Lecture slides", "notes": "Study notes",
}


def detect_document_type(text: str, ext: str) -> tuple[str, str]:
    """Return (type, human-readable reason)."""
    lower = (text or "")[:60000].lower()
    best, best_hits = None, []
    for doc_type, signals in TYPE_RULES.items():
        hits = [s for s in signals if s in lower]
        if len(hits) > len(best_hits):
            best, best_hits = doc_type, hits
    if best and len(best_hits) >= 3:
        return best, "Found: " + ", ".join(f"“{h}”" for h in best_hits[:6])
    if ext == "pptx":
        return "lecture_slides", "PowerPoint file without strong signals of another type"
    return "notes", "No strong signals of a resume, marksheet, question paper or syllabus"


def top_terms(text: str) -> Counter:
    words = re.findall(r"[a-z][a-z0-9+#-]{2,}", (text or "").lower())
    return Counter(w for w in words if w not in ENGLISH_STOP_WORDS and w not in EXTRA_STOP)
