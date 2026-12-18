"""Rule-based resume parser (explainable NLP).

Steps:
1. split the resume into sections by common headings (Education, Projects, Skills, ...)
2. find contact details with regular expressions
3. find skills by matching a curated skill list (with aliases) as whole words
4. estimate a proficiency level from WHERE a skill appears:
   only listed in "Skills"           -> Beginner
   used in a project or job          -> Intermediate
   used in projects/jobs 3+ times or in a certification -> Advanced
Every skill keeps an evidence sentence so the student can check (and correct) it.
"""
import re

from .catalog import skill_patterns

SECTION_HEADINGS = {
    "education": ["education", "academic details", "academics", "qualifications", "academic qualification"],
    "experience": ["experience", "work experience", "internships", "internship", "employment", "professional experience"],
    "projects": ["projects", "academic projects", "personal projects", "project work"],
    "skills": ["skills", "technical skills", "key skills", "core competencies", "technologies", "tools"],
    "certifications": ["certifications", "certificates", "courses", "online courses", "licenses"],
    "achievements": ["achievements", "awards", "accomplishments", "extracurricular", "activities", "positions of responsibility"],
    "summary": ["summary", "objective", "profile", "career objective", "about me"],
}
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?:\+?\d{1,3}[\s-]?)?\(?\d{3,5}\)?[\s-]?\d{3,5}[\s-]?\d{3,5}")
LINK = re.compile(r"(?:https?://)?(?:www\.)?(?:linkedin\.com/in/[\w-]+|github\.com/[\w-]+)", re.I)
DEGREE = re.compile(r"\b(b\.?\s?tech|b\.?e\b|m\.?\s?tech|bachelor|master|b\.?sc|m\.?sc|diploma|hsc|ssc|12th|10th|class x|class xii|ph\.?d|mba|bca|mca)", re.I)
SCORE = re.compile(r"\b(?:cgpa|gpa|sgpa|percentage|score)\s*[:\-]?\s*(\d{1,2}(?:\.\d{1,2})?)\s*(?:/\s*10|%)?", re.I)


def _heading_key(line):
    clean = re.sub(r"[^a-z ]", "", line.lower()).strip()
    if not clean or len(clean) > 40:
        return None
    for key, names in SECTION_HEADINGS.items():
        if clean in names:
            return key
    return None


def split_sections(text):
    sections = {"header": []}
    current = "header"
    for raw in text.splitlines():
        line = raw.strip(" \t•-*●▪◦|")
        if not line:
            continue
        key = _heading_key(line)
        if key:
            current = key
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return sections


def _blocks_to_lines(blocks_text):
    # DocuMind joins paragraphs with blank lines; PDFs may join lines. Keep it line-based.
    return "\n".join(l for l in blocks_text.splitlines())


def parse_resume(text):
    text = _blocks_to_lines(text or "")
    sections = split_sections(text)
    header = sections.get("header", [])
    name = None
    for line in header[:5]:
        if 2 <= len(line.split()) <= 4 and not EMAIL.search(line) and not any(ch.isdigit() for ch in line):
            name = line.title() if line.isupper() else line
            break

    skills = {}
    usage_sections = ("experience", "projects")
    for skill_name, pattern in skill_patterns():
        hits = {}
        for sec, lines in sections.items():
            for line in lines:
                if pattern.search(line):
                    hits.setdefault(sec, []).append(line)
        if not hits:
            continue
        used = sum(len(hits.get(s, [])) for s in usage_sections)
        level = 1
        if used >= 1:
            level = 2
        if used >= 3 or "certifications" in hits:
            level = 3
        evidence_sec = next((s for s in ("experience", "projects", "certifications", "skills") if s in hits), next(iter(hits)))
        skills[skill_name] = {"level": level, "sections": sorted(hits), "evidence": hits[evidence_sec][0][:280],
                              "evidence_section": evidence_sec}

    education = [l for l in sections.get("education", []) if DEGREE.search(l) or SCORE.search(l)] or sections.get("education", [])[:6]
    scores = [float(m.group(1)) for l in sections.get("education", []) for m in [SCORE.search(l)] if m]
    return {
        "name": name,
        "email": (EMAIL.search(text) or [None])[0] if EMAIL.search(text) else None,
        "phone": (PHONE.search(" ".join(header)) or [None])[0] if PHONE.search(" ".join(header)) else None,
        "links": sorted(set(m.group(0) for m in LINK.finditer(text))),
        "education": education[:8],
        "education_scores": scores[:4],
        "experience": sections.get("experience", [])[:15],
        "projects": sections.get("projects", [])[:15],
        "certifications": sections.get("certifications", [])[:10],
        "achievements": sections.get("achievements", [])[:10],
        "sections_found": sorted(k for k in sections if k != "header" and sections[k]),
        "skills": skills,
    }
