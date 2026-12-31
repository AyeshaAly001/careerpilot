"""Shapes the LLM must return, plus API request bodies."""

from typing import Literal

from pydantic import BaseModel, Field


class Experience(BaseModel):
    title: str
    company: str = ""
    period: str = ""
    highlights: list[str] = []


class Education(BaseModel):
    qualification: str
    institution: str = ""
    period: str = ""


class Project(BaseModel):
    name: str
    description: str = ""
    technologies: list[str] = []


class Profile(BaseModel):
    name: str = ""
    headline: str = ""
    summary: str = Field("", description="2-3 sentence professional summary")
    skills: list[str] = []
    experience: list[Experience] = []
    education: list[Education] = []
    projects: list[Project] = []


class Weakness(BaseModel):
    area: str
    issue: str
    suggestion: str


class CVReview(BaseModel):
    weaknesses: list[Weakness] = Field(description="At most 5, most important first")


class Requirement(BaseModel):
    skill: str = Field(description="Short name of one skill or qualification")
    importance: Literal["required", "preferred"]


class JobRequirements(BaseModel):
    title: str
    company: str = ""
    requirements: list[Requirement] = Field(description="4 to 14 distinct requirements")


class Judgement(BaseModel):
    id: int
    status: Literal["matched", "partial", "missing"]
    evidence: str = Field("", description="Exact quote copied from the CV, empty if missing")


class Judgements(BaseModel):
    judgements: list[Judgement]


class CVEdit(BaseModel):
    section: str
    current: str = Field(description="Exact text from the CV")
    suggested: str
    reason: str


class MatchAdvice(BaseModel):
    cv_edits: list[CVEdit] = Field(description="Up to 4 wording changes")


class PlannedQuestion(BaseModel):
    question: str
    competency: str


class QuestionPlan(BaseModel):
    questions: list[PlannedQuestion]


class AnswerEvaluation(BaseModel):
    relevance: int = Field(ge=1, le=5)
    depth: int = Field(ge=1, le=5)
    clarity: int = Field(ge=1, le=5)
    feedback: str
    advice: str = Field(
        description="What to add, as instructions such as 'Explain how you...'. Not a sample answer"
    )
    follow_up: str = Field("", description="One probing follow-up question, or empty")


class InterviewSummary(BaseModel):
    summary: str
    strengths: list[str]
    improvements: list[str]


class RoadmapResource(BaseModel):
    title: str = Field(description="A topic to search for, e.g. 'Kubernetes readiness probes'")
    kind: Literal["docs", "course", "video", "book", "practice"]


class RoadmapWeek(BaseModel):
    title: str
    objective: str
    tasks: list[str]
    resources: list[RoadmapResource] = []


class RoadmapPlan(BaseModel):
    weeks: list[RoadmapWeek]


# --- request bodies ---


class JobIn(BaseModel):
    description: str = Field(min_length=80, max_length=15_000)


class InterviewIn(BaseModel):
    kind: Literal["technical", "hr"] = "technical"
    role: str = Field("", max_length=120)
    job_id: str | None = None
    questions: int = Field(5, ge=2, le=8)


class AnswerIn(BaseModel):
    answer: str = Field(min_length=1, max_length=5000)


class ChatIn(BaseModel):
    kind: Literal["cv", "mentor"]
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None


class RoadmapIn(BaseModel):
    goal: str = Field(min_length=3, max_length=300)
    weeks: int = Field(4, ge=1, le=12)
    job_id: str | None = None


class TaskIn(BaseModel):
    week: int = Field(ge=0)
    task: int = Field(ge=0)
    done: bool
