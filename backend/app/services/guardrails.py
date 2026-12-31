"""Checks that hold model output to what the CV actually says."""

import re

from app.models.schemas import Profile
from app.rag.engine import tokenize

# Words that say nothing about which skill a requirement names.
GENERIC = {
    "ability", "advanced", "background", "building", "degree", "demonstrated", "design",
    "developing", "development", "engineer", "engineering", "experience", "expertise",
    "familiarity", "field", "good", "hands-on", "knowledge", "proficiency", "proven", "related",
    "skill", "skills", "software", "strong", "systems", "tools", "understanding", "using", "work",
    "working", "years",
}  # fmt: skip


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9+#]+", " ", text.lower()).strip()


def appears_in(phrase: str, source: str) -> bool:
    needle = normalize(phrase)
    return bool(needle) and f" {needle} " in f" {normalize(source)} "


def quote_supported(quote: str, source: str, threshold: float = 0.8) -> bool:
    """True if the quote is in the source, tolerating small copying slips.

    Compares three-word runs, so scattered shared words do not count as a quote.
    """
    if appears_in(quote, source):
        return True
    words = normalize(quote).split()
    if len(words) < 4:
        return False
    padded = f" {normalize(source)} "
    runs = [" ".join(words[i : i + 3]) for i in range(len(words) - 2)]
    return sum(f" {run} " in padded for run in runs) / len(runs) >= threshold


def _same_word(a: str, b: str) -> bool:
    """Equal, or sharing a long stem: mentoring/mentored, but not java/javascript."""
    if a == b:
        return True
    shorter = min(len(a), len(b))
    return shorter >= 6 and a[: max(5, shorter - 3)] == b[: max(5, shorter - 3)]


def is_named(skill: str, job_text: str) -> bool:
    """Whether a skill is a proper name (Kubernetes, SQL) and not a general ability."""
    found = re.search(rf"(?<!\w){re.escape(skill)}(?!\w)", job_text, re.IGNORECASE)
    return any(c.isupper() for c in (found.group() if found else skill))


def mentions(skill: str, text: str) -> bool:
    """Whether the text is about the skill, judged by shared words.

    Similarity models were tried here and could not separate related from unrelated evidence.
    """
    wanted = [w for w in tokenize(skill) if w not in GENERIC]
    if not wanted:
        return False
    present = set(tokenize(text))
    hits = [any(_same_word(w, p) for p in present) for w in wanted]
    capitalised = {w.lower() for w in re.findall(r"[\w+#./-]*[A-Z][\w+#./-]*", skill)}
    names = [hit for w, hit in zip(wanted, hits) if w in capitalised]
    either = re.search(r"\bor\b|/|,", skill)
    return any(hits) if either or not names else all(names)


def find_support(skill: str, quote: str, source: str) -> str:
    """The model's quote if it is genuine and on topic, else a CV line that is, else ''."""
    if quote_supported(quote, source) and mentions(skill, quote):
        return quote
    return next((x.strip(" -\u2022\t") for x in source.splitlines() if mentions(skill, x)), "")


def ground_profile(profile: Profile, source: str) -> tuple[Profile, list[str]]:
    """Drop extracted skills, employers, schools and projects that the CV never mentions."""
    removed: list[str] = []

    def keep(value: str) -> bool:
        if not value or appears_in(value, source):
            return True
        removed.append(value)
        return False

    grounded = profile.model_copy(
        update={
            "name": profile.name if keep(profile.name) else "",
            "skills": [s for s in dict.fromkeys(profile.skills) if s and keep(s)],
            "experience": [e for e in profile.experience if keep(e.company)],
            "education": [e for e in profile.education if keep(e.institution)],
            "projects": [
                p.model_copy(update={"technologies": [t for t in p.technologies if t and keep(t)]})
                for p in profile.projects
                if keep(p.name)
            ],
        }
    )
    return grounded, removed


def is_refusal(answer: str) -> bool:
    return normalize(answer).startswith(("the cv doesn t mention", "the cv does not mention"))


def clean_citations(answer: str, source_count: int) -> tuple[str, list[int]]:
    """Remove citation markers that point at no source; return the ones that remain."""
    # GPT-OSS models write citations as 【1】 or 【1†L2】, whatever the prompt asks for.
    answer = re.sub(r"\s*【(\d+)[^】]*】", r" [\1]", answer)
    used: list[int] = []

    def check(match: re.Match) -> str:
        numbers = [int(n) for n in re.findall(r"\d+", match.group())]
        valid = [n for n in numbers if 1 <= n <= source_count]
        used.extend(n for n in valid if n not in used)
        return "".join(f"[{n}]" for n in valid)

    return re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", check, answer).strip(), used
