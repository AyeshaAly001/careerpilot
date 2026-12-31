"""Learning roadmaps with weekly tasks. Resources carry a search link, never a guessed URL."""

import re
from urllib.parse import quote_plus

from sqlalchemy.orm import Session

from app.models.schemas import RoadmapPlan
from app.models.tables import CV, Job, Roadmap
from app.services.jobs import gaps
from app.services.llm import LLM


def _clean(text: str) -> str:
    """Drop a repeated "Week 1:" prefix and any author credit, which models often invent."""
    text = re.sub(r"^week \d+\s*[:\-]\s*", "", text.strip(), flags=re.IGNORECASE)
    return re.sub(r"\s+by [A-Z][\w.'-]+(?: [A-Z][\w.'-]+)+", "", text)


def create(db: Session, user_id: str, goal: str, weeks: int, cv: CV | None, job: Job | None):
    skills = ", ".join((cv.profile or {}).get("skills", [])) if cv else ""
    context = f"Goal: {goal}\nWeeks: {weeks}\nCurrent skills: {skills or 'unknown'}"
    if job:
        context += f"\nTarget job: {job.title}\nSkill gaps: {', '.join(gaps(job)) or 'none'}"
    plan = LLM(user_id).structured(
        f"Create a learning roadmap of exactly {weeks} weeks for someone studying part time. "
        "Prioritise the skill gaps and skip what the person already knows. Each week has 3-5 "
        "hands-on tasks that produce something checkable, and 1-3 search topics for finding "
        "material. Never name specific books, courses, authors or URLs: you may misremember them.",
        context,
        RoadmapPlan,
        task="roadmap",
    )
    if not plan.weeks:
        raise ValueError("empty roadmap")
    data = {
        "weeks": [
            {
                "title": _clean(w.title),
                "objective": w.objective,
                "tasks": [{"text": _clean(t), "done": False} for t in w.tasks],
                "resources": [
                    {
                        "title": _clean(r.title),
                        "kind": r.kind,
                        "url": f"https://www.google.com/search?q={quote_plus(f'{_clean(r.title)} {r.kind}')}",
                    }
                    for r in w.resources
                ],
            }
            for w in plan.weeks[:weeks]
        ]
    }
    roadmap = Roadmap(user_id=user_id, goal=goal, plan=data)
    db.add(roadmap)
    db.commit()
    return roadmap


def set_task(db: Session, roadmap: Roadmap, week: int, task: int, done: bool) -> None:
    weeks = [{**w, "tasks": [dict(t) for t in w["tasks"]]} for w in roadmap.plan["weeks"]]
    weeks[week]["tasks"][task]["done"] = done  # IndexError -> 404 in the API layer
    roadmap.plan = {"weeks": weeks}
    db.commit()


def progress(roadmap: Roadmap) -> int:
    tasks = [t["done"] for w in roadmap.plan["weeks"] for t in w["tasks"]]
    return round(100 * sum(tasks) / len(tasks)) if tasks else 0
