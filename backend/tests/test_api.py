import io
import json
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from reportlab.pdfgen.canvas import Canvas

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models.tables import CV, LLMCall, User
from app.services.demo import purge_expired
from app.services.llm import LLMError

JOB_TEXT = "Machine learning engineer at Acme. Needs Python, Kubernetes. FastAPI is a plus. " * 2


def pdf(lines):
    buffer = io.BytesIO()
    canvas = Canvas(buffer)
    for i, line in enumerate(lines):
        canvas.drawString(50, 800 - 16 * i, line)
    canvas.save()
    return buffer.getvalue()


def events(response):
    return [json.loads(x[6:]) for x in response.text.split("\n\n") if x.startswith("data: ")]


def make_job(client, guest, script):
    script.replies += [
        {"title": "ML Engineer", "company": "Acme", "requirements": [
            {"skill": "Python", "importance": "required"},
            {"skill": "Kubernetes", "importance": "required"},
            {"skill": "FastAPI", "importance": "preferred"}]},
        {"judgements": [
            {"id": 0, "status": "matched", "evidence": "Languages: Python, SQL, Bash"},
            {"id": 1, "status": "matched", "evidence": "Ran Kubernetes clusters in production"},
            {"id": 2, "status": "partial", "evidence": "document classification service with FastAPI"}]},
        {"cv_edits": [
            {"section": "Skills", "current": "text that is not in the CV", "suggested": "x", "reason": "y"},
            {"section": "Experience", "current": "Mentored two junior data scientists.", "suggested": "x", "reason": "y"}]},
    ]  # fmt: skip
    response = client.post("/api/jobs", json={"description": JOB_TEXT}, headers=guest)
    assert response.status_code == 201, response.text
    return response.json()


def test_auth_is_required_and_forged_tokens_fail(client):
    assert client.get("/api/cv").status_code == 401
    exp = datetime.now(UTC) + timedelta(hours=1)
    forged = jwt.encode({"sub": "x", "iss": "careerpilot-demo", "exp": exp}, "w" * 40)
    assert client.get("/api/cv", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_supabase_token_creates_a_user(client):
    claims = {
        "sub": "user-1", "email": "a@example.com", "aud": "authenticated",
        "iss": "https://project.supabase.co/auth/v1",
        "exp": datetime.now(UTC) + timedelta(hours=1),
    }  # fmt: skip
    good = jwt.encode(claims, "s" * 40)
    headers = {"Authorization": f"Bearer {good}"}
    assert client.get("/api/me", headers=headers).json() == {
        "email": "a@example.com", "is_guest": False}  # fmt: skip
    wrong = jwt.encode({**claims, "aud": "anon"}, "s" * 40)
    assert client.get("/api/me", headers={"Authorization": f"Bearer {wrong}"}).status_code == 401


def test_upload_extracts_a_grounded_profile(client, guest, script):
    script.replies += [
        {"name": "Ada Moss", "skills": ["Rust", "Haskell"]},
        {"weaknesses": [{"area": "a", "issue": "b", "suggestion": "c"}]},
    ]
    data = pdf(["Ada Moss", "Skills", "Rust, Go, Terraform", "Experience",
                "Platform engineer at Fernhill Systems from 2020 to 2025, running build tooling",
                "Cut deployment time from 40 minutes to 6 minutes for twelve product teams"])
    files = {"file": ("cv.pdf", data, "application/pdf")}
    assert client.post("/api/cv", files=files, headers=guest).status_code == 202
    cv = client.get("/api/cv", headers=guest).json()
    assert cv["status"] == "ready"
    assert cv["profile"]["skills"] == ["Rust"]
    assert cv["profile"]["removed_claims"] == ["Haskell"]


def test_failed_analysis_can_be_retried(client, guest, script):
    script.replies.append(LLMError("busy"))
    lines = [f"Line {i} describing relevant professional work in detail" for i in range(6)]
    client.post("/api/cv", files={"file": ("cv.pdf", pdf(lines))}, headers=guest)
    cv = client.get("/api/cv", headers=guest).json()
    assert (cv["status"], cv["error"]) == ("failed", "busy")
    script.replies += [{"name": ""}, {"weaknesses": []}]
    client.post(f"/api/cv/{cv['id']}/retry", headers=guest)
    assert client.get("/api/cv", headers=guest).json()["status"] == "ready"


@pytest.mark.parametrize("data", [b"hello", b"", pdf(["short"])])
def test_unusable_files_are_rejected(client, guest, data):
    response = client.post("/api/cv", files={"file": ("cv.pdf", data)}, headers=guest)
    assert response.status_code == 422


def test_job_match_rejects_fabricated_evidence(client, guest, script):
    job = make_job(client, guest, script)
    rows = {r["skill"]: r for r in job["report"]["requirements"]}
    assert rows["Python"]["status"] == "matched"
    assert rows["Kubernetes"]["status"] == "missing" and rows["Kubernetes"]["unverified"]
    assert rows["FastAPI"]["status"] == "partial"
    assert job["score"] == 50
    assert len(job["report"]["cv_edits"]) == 1
    assert job["report"]["summary"] == (
        "Your CV clearly shows 1 of 3 requirements. It doesn't show Kubernetes."
    )


def test_users_cannot_reach_each_others_data(client, guest, script):
    job = make_job(client, guest, script)
    other = {"Authorization": f"Bearer {client.post('/api/auth/demo').json()['token']}"}
    assert client.get("/api/jobs", headers=other).json() == []
    assert client.delete(f"/api/jobs/{job['id']}", headers=other).status_code == 404
    body = {"kind": "hr", "job_id": job["id"]}
    assert client.post("/api/interviews", json=body, headers=other).status_code == 404


def test_interview_flow(client, guest, script):
    def evaluation(n, follow_up="", advice="Explain why."):
        return {"relevance": n, "depth": n, "clarity": n, "feedback": "f",
                "advice": advice, "follow_up": follow_up}  # fmt: skip

    script.replies.append({"questions": [{"question": "Q1", "competency": "c"},
                                         {"question": "Q2", "competency": "c"}]})
    body = {"kind": "technical", "role": "ML Engineer", "questions": 2}
    interview = client.post("/api/interviews", json=body, headers=guest).json()
    url = f"/api/interviews/{interview['id']}"
    assert [t["question"] for t in interview["turns"]] == ["Q1"]
    assert client.post(f"{url}/finish", headers=guest).status_code == 409

    script.replies += [evaluation(2, "Why?"), evaluation(2, "Again?", "I pruned layers."), evaluation(5, "More?")]
    state = client.post(f"{url}/answer", json={"answer": "x"}, headers=guest).json()
    assert state["turns"][-1]["question"] == "Why?"
    state = client.post(f"{url}/answer", json={"answer": "x"}, headers=guest).json()
    assert state["turns"][-1]["question"] == "Q2"  # a follow-up is never followed up
    state = client.post(f"{url}/answer", json={"answer": "x"}, headers=guest).json()
    assert state["total"] == 3
    advice = [t["evaluation"]["advice"] for t in state["turns"]]
    assert advice == ["Explain why.", "", "Explain why."]  # no invented first-person answers
    assert client.post(f"{url}/answer", json={"answer": "x"}, headers=guest).status_code == 409

    script.replies.append({"summary": "s", "strengths": ["a"], "improvements": ["b"]})
    done = client.post(f"{url}/finish", headers=guest).json()
    assert done["status"] == "completed" and done["report"]["overall"] == 50


def test_cv_chat_cites_sources_and_keeps_history(client, guest, script):
    script.replies += ["Northgate Analytics [1][9]", "Brightwater Retail [1]"]
    body = {"kind": "cv", "message": "Where do they work, Northgate Analytics?"}
    final = events(client.post("/api/chat", json=body, headers=guest))
    conversation, answer = final[0]["data"], final[-1]["data"]
    assert answer["content"] == "Northgate Analytics [1]"
    assert "Northgate" in answer["sources"][0]["text"]
    follow = {"kind": "cv", "message": "And before?", "conversation_id": conversation}
    client.post("/api/chat", json=follow, headers=guest)
    assert [m["role"] for m in script.prompts[-1][1]] == ["system", "user", "assistant", "user"]
    stored = client.get(f"/api/conversations/{conversation}", headers=guest).json()
    assert [m["role"] for m in stored] == ["user", "assistant"] * 2


def test_cv_chat_retries_a_reply_without_words(client, guest, script):
    body = {"kind": "cv", "message": "Where do they work?"}
    script.replies += ["[1]", "Northgate Analytics [1]"]
    final = events(client.post("/api/chat", json=body, headers=guest))[-1]
    assert final["data"]["content"] == "Northgate Analytics [1]"
    script.replies += ["[1]", "[2]"]
    assert events(client.post("/api/chat", json=body, headers=guest))[-1]["type"] == "error"


def test_a_refusal_carries_no_source(client, guest, script):
    script.replies.append("The CV doesn't mention that. [1]")
    body = {"kind": "cv", "message": "What is their salary?"}
    final = events(client.post("/api/chat", json=body, headers=guest))[-1]["data"]
    assert final == {"content": "The CV doesn't mention that.", "sources": []}


def test_mentor_uses_tools_and_remembers(client, guest, script):
    script.replies += [
        [("remember", {"fact": "Wants to become a platform engineer"}), ("nope", {})],
        "Noted.",
        "Hello again.",
    ]
    body = {"kind": "mentor", "message": "I want to become a platform engineer"}
    stream = events(client.post("/api/chat", json=body, headers=guest))
    assert [e["data"] for e in stream if e["type"] == "tool"] == ["remember", "nope"]
    outputs = [m["content"] for m in script.prompts[-1][1] if m["role"] == "tool"]
    assert outputs[0] == "Saved." and outputs[1].startswith("Error")
    # A brand new conversation still knows.
    client.post("/api/chat", json={"kind": "mentor", "message": "hi"}, headers=guest)
    assert "platform engineer" in script.prompts[-1][1][0]["content"]
    assert len(client.get("/api/memories", headers=guest).json()) == 1


def test_mentor_stops_calling_tools(client, guest, script):
    script.replies += [[("job_matches", {})]] * 4 + ["Done."]
    body = {"kind": "mentor", "message": "loop"}
    stream = events(client.post("/api/chat", json=body, headers=guest))
    assert stream[-1]["data"]["content"] == "Done."
    assert script.prompts[-1][2]["tools"] is None


def test_failed_chat_reports_error_and_stores_nothing(client, guest, script):
    script.replies.append(LLMError("busy"))
    stream = events(client.post("/api/chat", json={"kind": "mentor", "message": "x"}, headers=guest))
    assert stream[-1] == {"type": "error", "data": "busy"}
    assert client.get(f"/api/conversations/{stream[0]['data']}", headers=guest).json() == []


def test_roadmap_progress(client, guest, script):
    script.replies.append({"weeks": [{"title": "Week 1: Pods", "objective": "o",
                                      "tasks": ["Read 'K8s' by Ann Lee", "b"],
                                      "resources": [{"title": "Docs & more", "kind": "docs"}]}]})
    body = {"goal": "Learn Kubernetes", "weeks": 1}
    roadmap = client.post("/api/roadmaps", json=body, headers=guest).json()
    assert roadmap["weeks"][0]["resources"][0]["url"].endswith("q=Docs+%26+more+docs")
    assert roadmap["weeks"][0]["title"] == "Pods"
    assert roadmap["weeks"][0]["tasks"][0]["text"] == "Read 'K8s'"
    url = f"/api/roadmaps/{roadmap['id']}/tasks"
    patch = {"week": 0, "task": 1, "done": True}
    assert client.patch(url, json=patch, headers=guest).json()["progress"] == 50
    assert client.patch(url, json={**patch, "task": 9}, headers=guest).status_code == 404


def test_daily_limit(client, guest):
    user_id = jwt.decode(guest["Authorization"][7:], options={"verify_signature": False})["sub"]
    with SessionLocal() as db:
        for _ in range(get_settings().guest_daily_calls):
            db.add(LLMCall(user_id=user_id, task="t", provider="p", model="m", ok=True, latency_ms=1))
        db.commit()
    body = {"kind": "mentor", "message": "x"}
    assert client.post("/api/chat", json=body, headers=guest).status_code == 429
    row = client.get("/api/usage", headers=guest).json()[0]
    assert (row["calls"], row["avg_latency_ms"], row["tokens"]) == (60, 1, 0)


def test_deleting_an_account_removes_everything(client, guest, script):
    make_job(client, guest, script)
    user_id = jwt.decode(guest["Authorization"][7:], options={"verify_signature": False})["sub"]
    assert client.delete("/api/me", headers=guest).status_code == 204
    assert client.get("/api/cv", headers=guest).status_code == 401
    with SessionLocal() as db:
        assert db.query(CV).filter_by(user_id=user_id).count() == 0


def test_expired_guests_are_purged(client):
    with SessionLocal() as db:
        db.add(User(id="old", is_guest=True, created_at=datetime.now(UTC) - timedelta(days=3)))
        db.add(User(id="kept", is_guest=False, created_at=datetime.now(UTC) - timedelta(days=3)))
        db.commit()
        purge_expired(db)
        assert db.get(User, "old") is None and db.get(User, "kept") is not None
