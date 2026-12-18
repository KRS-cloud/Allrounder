"""Reference data: the skill list and the career profiles (from data/*.json).
Inserted once; admins can later edit careers in the database."""
import json
import os
import re
from functools import lru_cache

from ...extensions import db
from ...models import CareerProfile, Skill

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def _load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as fh:
        return json.load(fh)


@lru_cache(maxsize=1)
def resources():
    return _load("resources.json")


def ensure_seeded():
    """Insert any missing skills and careers. Safe to call many times."""
    changed = False
    existing = {s.skill_name for s in Skill.query.all()}
    for name, info in _load("skills.json").items():
        if name not in existing:
            db.session.add(Skill(skill_name=name, category=info["category"], aliases=info["aliases"]))
            changed = True
    careers = {c.career_name for c in CareerProfile.query.all()}
    for c in _load("careers.json"):
        if c["career_name"] not in careers:
            db.session.add(CareerProfile(**c))
            changed = True
    if changed:
        db.session.commit()
        skill_patterns.cache_clear()


@lru_cache(maxsize=1)
def skill_patterns():
    """[(skill_name, compiled regex)] – aliases match as whole words (c++ and node.js included)."""
    out = []
    for skill in Skill.query.all():
        aliases = sorted(set([skill.skill_name.lower()] + [a.lower() for a in skill.aliases]), key=len, reverse=True)
        body = "|".join(re.escape(a) for a in aliases)
        out.append((skill.skill_name, re.compile(rf"(?<![\w+#.]){'(?:' + body + ')'}(?![\w+#])", re.I)))
    return out
