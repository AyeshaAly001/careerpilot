"""Tools the mentor may call. Each is a thin wrapper over a specialised service."""

import json
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.memory.store import remember
from app.models.tables import CV, Interview, Job, Roadmap
from app.rag.engine import retrieve
from app.services import roadmaps
from app.services.cvs import current_cv
from app.services.jobs import gaps


@dataclass
class ToolContext:
    db: Session
    user_id: str

    @property
    def cv(self) -> CV | None:
        return current_cv(self.db, self.user_id)


class NoArgs(BaseModel):
    pass


class SearchCV(BaseModel):
    query: str = Field(description="What to look for, e.g. 'leadership experience'")


class CreateRoadmap(BaseModel):
    goal: str = Field(description="What the user wants to learn or become")
    weeks: int = Field(4, ge=1, le=12)


class Remember(BaseModel):
    fact: str = Field(
        description="One lasting fact in the user's own terms, keeping details such as role, level and dates"
    )


def _recent(ctx: ToolContext, table, limit: int = 5) -> list:
    query = select(table).where(table.user_id == ctx.user_id)
    return list(ctx.db.scalars(query.order_by(table.created_at.desc()).limit(limit)))


def search_cv(ctx: ToolContext, args: SearchCV):
    if not ctx.cv:
        return "The user has not uploaded a CV."
    return [{"section": c.section, "text": c.text} for c in retrieve(ctx.db, ctx.cv.id, args.query)]


def job_matches(ctx: ToolContext, _args: NoArgs):
    jobs = _recent(ctx, Job)
    return [
        {"title": j.title, "company": j.company, "score": j.score, "gaps": gaps(j)} for j in jobs
    ] or "No job descriptions have been analysed yet. The Job match page does this."


def interview_results(ctx: ToolContext, _args: NoArgs):
    done = [i for i in _recent(ctx, Interview) if i.report]
    return [
        {
            "role": i.role,
            "kind": i.kind,
            "score": i.report["overall"],
            "improvements": i.report["improvements"],
        }
        for i in done
    ] or "No mock interviews completed yet. The Interviews page runs them."


def roadmap_progress(ctx: ToolContext, _args: NoArgs):
    return [
        {
            "goal": r.goal,
            "percent_done": roadmaps.progress(r),
            "weeks": [w["title"] for w in r.plan["weeks"]],
        }
        for r in _recent(ctx, Roadmap, 3)
    ] or "No roadmap exists yet."


def create_roadmap(ctx: ToolContext, args: CreateRoadmap):
    jobs = _recent(ctx, Job, 1)
    roadmap = roadmaps.create(
        ctx.db, ctx.user_id, args.goal, args.weeks, ctx.cv, jobs[0] if jobs else None
    )
    weeks = [{"title": w["title"], "objective": w["objective"]} for w in roadmap.plan["weeks"]]
    return {"saved_to": "Roadmap page", "weeks": weeks}


def save_memory(ctx: ToolContext, args: Remember):
    return remember(ctx.db, ctx.user_id, args.fact)


@dataclass
class Tool:
    description: str
    args: type[BaseModel]
    run: Callable


TOOLS = {
    "search_cv": Tool("Search the user's CV for evidence.", SearchCV, search_cv),
    "job_matches": Tool(
        "List analysed jobs with match scores and skill gaps.", NoArgs, job_matches
    ),
    "interview_results": Tool(
        "List mock interview scores and improvement areas.", NoArgs, interview_results
    ),
    "roadmap_progress": Tool(
        "List existing learning roadmaps and progress.", NoArgs, roadmap_progress
    ),
    "create_roadmap": Tool(
        "Create and save a new weekly learning roadmap. Use only when the user asks for a plan.",
        CreateRoadmap,
        create_roadmap,
    ),
    "remember": Tool(
        "Save a lasting fact about the user: goals, preferences or constraints.",
        Remember,
        save_memory,
    ),
}


def specs() -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": tool.description,
                "parameters": tool.args.model_json_schema(),
            },
        }
        for name, tool in TOOLS.items()
    ]


def run_tool(ctx: ToolContext, name: str, arguments: str) -> str:
    """Tool failures go back to the model as text so it can recover or explain."""
    tool = TOOLS.get(name)
    if tool is None:
        return f"Error: there is no tool named {name}."
    try:
        args = tool.args.model_validate_json(arguments or "{}")
    except ValidationError as exc:
        return f"Error: invalid arguments: {exc}"
    result = tool.run(ctx, args)
    return result if isinstance(result, str) else json.dumps(result)
