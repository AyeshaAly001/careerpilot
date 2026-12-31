import json
import logging
from collections.abc import Iterator

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.agents.chat import answer_from_cv, mentor
from app.core.config import get_settings
from app.core.db import SessionLocal, get_db
from app.core.security import SlidingWindow, ai_user, current_user, issue_guest_token
from app.models import schemas as s
from app.models.tables import (
    CV,
    Conversation,
    Interview,
    Job,
    LLMCall,
    Memory,
    Message,
    Roadmap,
    User,
)
from app.rag import engine
from app.services import cvs, demo, interviews, jobs, roadmaps
from app.services.llm import LLM, LLMError, configured_providers

log = logging.getLogger("careerpilot.api")
router = APIRouter(prefix="/api")
demo_limit = SlidingWindow(get_settings().demo_sessions_per_ip_hour, 3600)
HISTORY_MESSAGES = 8


def owned(db: Session, table, item_id: str, user: User):
    """Another user's row looks exactly like a missing one."""
    item = db.get(table, item_id)
    if item is None or item.user_id != user.id:
        raise HTTPException(404, "Not found.")
    return item


def ready_cv(db: Session, user: User) -> CV:
    cv = cvs.current_cv(db, user.id)
    if cv is None:
        raise HTTPException(409, "Upload a CV first.")
    if cv.status == "processing":
        raise HTTPException(409, "Your CV is still being analysed. Try again in a moment.")
    return cv


def newest(db: Session, table, user: User) -> list:
    query = select(table).where(table.user_id == user.id).order_by(table.created_at.desc())
    return list(db.scalars(query.limit(100)))


# --- session ---


@router.get("/health")
def health():
    return {"status": "ok", "providers": [p.name for p in configured_providers()]}


@router.post("/auth/demo")
def demo_session(request: Request, db: Session = Depends(get_db)):
    if not demo_limit.allow(request.client.host if request.client else "unknown"):
        raise HTTPException(429, "Too many demo sessions from this network. Try again later.")
    return {"token": issue_guest_token(demo.create_guest(db).id)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"email": user.email, "is_guest": user.is_guest}


@router.delete("/me", status_code=204)
def delete_me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    demo.delete_user(db, user)


# --- CV ---


def cv_out(cv: CV) -> dict:
    return {
        "id": cv.id,
        "filename": cv.filename,
        "status": cv.status,
        "error": cv.error,
        "profile": cv.profile,
        "created_at": cv.created_at,
    }


@router.get("/cv")
def get_cv(user: User = Depends(current_user), db: Session = Depends(get_db)):
    cv = cvs.current_cv(db, user.id)
    return cv_out(cv) if cv else None


@router.post("/cv", status_code=202)
def upload_cv(
    file: UploadFile,
    background: BackgroundTasks,
    user: User = Depends(ai_user),
    db: Session = Depends(get_db),
):
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Choose a PDF smaller than {get_settings().max_upload_mb} MB.")
    try:
        pages = cvs.read_pdf(data)
    except cvs.BadCV as exc:
        raise HTTPException(422, str(exc)) from exc
    cv = cvs.add_cv(db, user.id, file.filename or "cv.pdf", pages)
    background.add_task(cvs.process_cv, cv.id)
    return cv_out(cv)


@router.post("/cv/{cv_id}/retry", status_code=202)
def retry_cv(
    cv_id: str,
    background: BackgroundTasks,
    user: User = Depends(ai_user),
    db: Session = Depends(get_db),
):
    cv = owned(db, CV, cv_id, user)
    if cv.status == "failed":
        cv.status, cv.error = "processing", None
        db.commit()
        background.add_task(cvs.process_cv, cv.id)
    return cv_out(cv)


@router.delete("/cv/{cv_id}", status_code=204)
def delete_cv(cv_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    cv = owned(db, CV, cv_id, user)
    engine.delete_index([cv.id])
    db.delete(cv)
    db.commit()


# --- jobs ---


def job_out(job: Job) -> dict:
    return {
        "id": job.id,
        "title": job.title,
        "company": job.company,
        "score": job.score,
        "report": job.report,
        "created_at": job.created_at,
    }


@router.get("/jobs")
def list_jobs(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [job_out(j) for j in newest(db, Job, user)]


@router.post("/jobs", status_code=201)
def create_job(body: s.JobIn, user: User = Depends(ai_user), db: Session = Depends(get_db)):
    job = jobs.analyze_job(db, user.id, ready_cv(db, user), body.description)
    return job_out(job)


@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(job_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(owned(db, Job, job_id, user))
    db.commit()


# --- interviews ---


def interview_out(interview: Interview) -> dict:
    current = interviews.next_index(interview)
    # Later questions stay hidden so the session feels like an interview.
    visible = interview.turns if current is None else interview.turns[: current + 1]
    return {
        "id": interview.id,
        "kind": interview.kind,
        "role": interview.role,
        "status": interview.status,
        "turns": visible,
        "total": len(interview.turns),
        "report": interview.report,
        "created_at": interview.created_at,
    }


@router.get("/interviews")
def list_interviews(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [interview_out(i) for i in newest(db, Interview, user)]


@router.post("/interviews", status_code=201)
def start_interview(
    body: s.InterviewIn, user: User = Depends(ai_user), db: Session = Depends(get_db)
):
    cv = ready_cv(db, user)
    job = owned(db, Job, body.job_id, user) if body.job_id else None
    role = job.title if job else body.role.strip()
    if not role:
        raise HTTPException(422, "Enter a role or choose an analysed job.")
    return interview_out(interviews.start(db, user.id, cv, job, body.kind, role, body.questions))


@router.post("/interviews/{interview_id}/answer")
def answer_question(
    interview_id: str,
    body: s.AnswerIn,
    user: User = Depends(ai_user),
    db: Session = Depends(get_db),
):
    interview = owned(db, Interview, interview_id, user)
    if interview.status != "active" or interviews.next_index(interview) is None:
        raise HTTPException(409, "This interview has no open question.")
    interviews.answer(db, interview, body.answer)
    return interview_out(interview)


@router.post("/interviews/{interview_id}/finish")
def finish_interview(
    interview_id: str, user: User = Depends(ai_user), db: Session = Depends(get_db)
):
    interview = owned(db, Interview, interview_id, user)
    if not any("evaluation" in t for t in interview.turns):
        raise HTTPException(409, "Answer at least one question first.")
    if interview.status == "active":
        interviews.finish(db, interview)
    return interview_out(interview)


@router.delete("/interviews/{interview_id}", status_code=204)
def delete_interview(
    interview_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    db.delete(owned(db, Interview, interview_id, user))
    db.commit()


# --- roadmaps ---


def roadmap_out(roadmap: Roadmap) -> dict:
    return {
        "id": roadmap.id,
        "goal": roadmap.goal,
        "weeks": roadmap.plan["weeks"],
        "progress": roadmaps.progress(roadmap),
        "created_at": roadmap.created_at,
    }


@router.get("/roadmaps")
def list_roadmaps(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [roadmap_out(r) for r in newest(db, Roadmap, user)]


@router.post("/roadmaps", status_code=201)
def create_roadmap(body: s.RoadmapIn, user: User = Depends(ai_user), db: Session = Depends(get_db)):
    job = owned(db, Job, body.job_id, user) if body.job_id else None
    cv = cvs.current_cv(db, user.id)
    return roadmap_out(roadmaps.create(db, user.id, body.goal, body.weeks, cv, job))


@router.patch("/roadmaps/{roadmap_id}/tasks")
def update_task(
    roadmap_id: str,
    body: s.TaskIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    roadmap = owned(db, Roadmap, roadmap_id, user)
    try:
        roadmaps.set_task(db, roadmap, body.week, body.task, body.done)
    except IndexError as exc:
        raise HTTPException(404, "Not found.") from exc
    return roadmap_out(roadmap)


@router.delete("/roadmaps/{roadmap_id}", status_code=204)
def delete_roadmap(
    roadmap_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    db.delete(owned(db, Roadmap, roadmap_id, user))
    db.commit()


# --- chat and memory ---


@router.get("/conversations")
def list_conversations(
    kind: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    return [
        {"id": c.id, "title": c.title, "created_at": c.created_at}
        for c in newest(db, Conversation, user)
        if c.kind == kind
    ]


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    owned(db, Conversation, conversation_id, user)
    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at)
    )
    return [{"role": m.role, "content": m.content, **(m.meta or {})} for m in rows]


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    db.delete(owned(db, Conversation, conversation_id, user))
    db.commit()


def _sse(kind: str, data: object) -> str:
    return f"data: {json.dumps({'type': kind, 'data': data})}\n\n"


def _chat_events(user_id: str, cv_id: str | None, conversation_id: str, text: str) -> Iterator[str]:
    # Owns its session: the request's one may close before the stream ends.
    with SessionLocal() as db:
        yield _sse("conversation", conversation_id)
        try:
            recent = db.scalars(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.created_at.desc())
                .limit(HISTORY_MESSAGES)
            )
            history = [{"role": m.role, "content": m.content} for m in reversed(list(recent))]
            llm = LLM(user_id)
            events = (
                answer_from_cv(llm, db, db.get(CV, cv_id), text, history)
                if cv_id
                else mentor(llm, db, user_id, text, history)
            )
            for kind, data in events:
                if kind == "final":
                    meta = {k: v for k, v in data.items() if k != "content"}
                    # Stored together, so a failed turn never leaves half an exchange.
                    question = Message(conversation_id=conversation_id, role="user", content=text)
                    db.add(question)
                    db.flush()
                    db.add(
                        Message(
                            conversation_id=conversation_id,
                            role="assistant",
                            content=data["content"],
                            meta=meta,
                        )
                    )
                    db.commit()
                yield _sse(kind, data)
        except LLMError as exc:
            yield _sse("error", str(exc))
        except Exception:
            log.exception("chat failed")
            yield _sse("error", "Something went wrong. Please try again.")


@router.post("/chat")
def chat(body: s.ChatIn, user: User = Depends(ai_user), db: Session = Depends(get_db)):
    cv_id = ready_cv(db, user).id if body.kind == "cv" else None
    if body.conversation_id:
        conversation = owned(db, Conversation, body.conversation_id, user)
        if conversation.kind != body.kind:
            raise HTTPException(404, "Not found.")
    else:
        conversation = Conversation(user_id=user.id, kind=body.kind, title=body.message[:80])
        db.add(conversation)
        db.commit()
    return StreamingResponse(
        _chat_events(user.id, cv_id, conversation.id, body.message),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/memories")
def list_memories(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": m.id, "content": m.content} for m in newest(db, Memory, user)]


@router.delete("/memories/{memory_id}", status_code=204)
def delete_memory(
    memory_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    db.delete(owned(db, Memory, memory_id, user))
    db.commit()


# --- evaluation and observability ---


@router.get("/evaluations")
def evaluations():
    results = get_settings().datasets_dir / "results"
    files = {"retrieval": results / "retrieval.json"}
    models = [json.loads(p.read_text()) for p in sorted(results.glob("answers-*.json"))]
    return {
        **{k: json.loads(p.read_text()) if p.exists() else None for k, p in files.items()},
        "answers": models,
    }


@router.get("/usage")
def usage(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The caller's own LLM activity by task."""
    rows = db.execute(
        select(
            LLMCall.task,
            LLMCall.provider,
            LLMCall.model,
            func.count(),
            func.sum(case((LLMCall.ok, 0), else_=1)),
            func.avg(LLMCall.latency_ms),
            func.sum(LLMCall.prompt_tokens + LLMCall.completion_tokens),
        )
        .where(LLMCall.user_id == user.id)
        .group_by(LLMCall.task, LLMCall.provider, LLMCall.model)
        .order_by(LLMCall.task)
    )
    keys = ("task", "provider", "model", "calls", "errors", "avg_latency_ms", "tokens")
    return [
        {**dict(zip(keys, row)), "avg_latency_ms": round(row[5]), "tokens": int(row[6] or 0)}
        for row in rows
    ]


@router.get("/ready", include_in_schema=False)
def ready(db: Session = Depends(get_db)):
    db.execute(select(1))
    return Response(status_code=204)
