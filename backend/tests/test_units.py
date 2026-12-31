import json

import httpx
import pytest

from app.core.security import SlidingWindow
from app.evaluation.run import is_correct
from app.models.schemas import Profile
from app.rag.chunking import chunk_pages
from app.rag.engine import fuse, tokenize
from app.services import llm as llm_module
from app.services.guardrails import clean_citations, ground_profile, quote_supported
from app.services.interviews import rubric_scores
from app.services.jobs import score, verify
from app.services.llm import LLM, LLMError, LLMResult, Provider, _merge_tool_delta, parse_json

CV = "Built a claims service with FastAPI and PyTorch at Northgate Analytics. Knows C++ and SQL."


def test_chunks_respect_sections_pages_and_size():
    pages = ["Ada\nSummary\nEngineer.\nSkills\n" + "\n".join(f"skill {i} " * 8 for i in range(20)),
             "Education:\nBSc Maths"]
    chunks = chunk_pages(pages, max_chars=300)
    assert [c.ordinal for c in chunks] == list(range(len(chunks)))
    assert {c.section for c in chunks} == {"Header", "Summary", "Skills", "Education"}
    assert chunks[-1].page == 2 and chunks[-1].text == "BSc Maths"
    assert all(len(c.text) <= 420 for c in chunks)


def test_chunking_keeps_all_of_a_run_on_line():
    text = " ".join(f"word{i}" for i in range(400))
    joined = " ".join(c.text for c in chunk_pages([text], max_chars=300))
    assert all(f"word{i}" in joined.split() for i in range(400))


def test_tokenize_keeps_technical_terms():
    assert tokenize("Knows C++, Node.js and CI/CD.") == ["knows", "c++", "node.js", "ci/cd"]


def test_fusion_prefers_items_found_by_both():
    assert fuse([["a", "b", "c"], ["b", "d"]])[0] == "b"


def test_quote_support():
    assert quote_supported("claims service with FastAPI", CV)
    assert not quote_supported("Led a Kubernetes migration for the platform team", CV)
    assert not quote_supported("Java", CV)
    assert not quote_supported("", CV)


RESUME = """Built a claims service with FastAPI and PyTorch.
Built Tableau dashboards used by 25 store managers.
Mentored two junior data scientists.
Tools: Docker, Git, GitHub Actions
Cloud: AWS S3 and EC2
Knows JavaScript"""
WANTED = "Needs Docker, Kubernetes, Java, Terraform, AWS or GCP, mentoring engineers, leadership."


@pytest.mark.parametrize(
    ("skill", "claim", "quote", "status", "evidence"),
    [
        # Real quotes that say nothing about the skill, as a small model produced them.
        ("Kubernetes", "matched", "Built a claims service with FastAPI and PyTorch.", "missing", ""),
        ("Terraform", "matched", "Built Tableau dashboards used by 25 store managers.", "missing", ""),
        ("Java", "matched", "Knows JavaScript", "missing", ""),
        # The skill is there, so a better line replaces the wrong quote.
        ("Docker", "matched", "Built a claims service with FastAPI and PyTorch.", "matched",
         "Tools: Docker, Git, GitHub Actions"),
        ("Docker", "missing", "", "partial", "Tools: Docker, Git, GitHub Actions"),
        ("mentoring engineers", "matched", "Mentored two junior data scientists.", "matched",
         "Mentored two junior data scientists."),
        ("AWS or GCP", "matched", "Cloud: AWS S3 and EC2", "matched", "Cloud: AWS S3 and EC2"),
        # A general skill can be shown in other words, but only as a flagged guess.
        ("leadership", "matched", "Mentored two junior data scientists.", "partial",
         "Mentored two junior data scientists."),
    ],
)  # fmt: skip
def test_match_evidence_must_be_about_the_skill(skill, claim, quote, status, evidence):
    result = verify(skill, claim, quote, RESUME, WANTED)
    assert (result["status"], result["evidence"]) == (status, evidence)


def test_grounding_removes_invented_claims():
    profile = Profile(
        skills=["FastAPI", "Kubernetes", "C++"],
        experience=[{"title": "Eng", "company": "Northgate Analytics"},
                    {"title": "Eng", "company": "Google"}],
    )
    grounded, removed = ground_profile(profile, CV)
    assert grounded.skills == ["FastAPI", "C++"]
    assert [e.company for e in grounded.experience] == ["Northgate Analytics"]
    assert set(removed) == {"Kubernetes", "Google"}


def test_citations_out_of_range_are_removed():
    assert clean_citations("A [1], B [7] and C [2, 9].", 3) == ("A [1], B  and C [2].", [1, 2])


def test_other_citation_styles_are_understood():
    assert clean_citations("Works at Acme【1】. Led four【2†L3】.", 2) == (
        "Works at Acme [1]. Led four [2].", [1, 2])  # fmt: skip


def test_job_score_weights_required_skills():
    rows = [{"importance": "required", "status": "matched"},
            {"importance": "required", "status": "missing"},
            {"importance": "preferred", "status": "partial"}]
    assert score(rows) == 50
    assert score([]) == 0


def test_rubric_spans_zero_to_hundred():
    def turns(n):
        return [{"evaluation": {"relevance": n, "depth": n, "clarity": n}}]

    assert rubric_scores(turns(1))["overall"] == 0
    assert rubric_scores(turns(5))["overall"] == 100


def test_parse_json_tolerates_fences():
    assert parse_json('Sure!\n```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(ValueError):
        parse_json("no")


def test_tool_deltas_merge_with_and_without_index():
    calls = []
    _merge_tool_delta(calls, {"index": 0, "id": "x", "function": {"name": "f", "arguments": '{"a"'}})
    _merge_tool_delta(calls, {"index": 0, "function": {"arguments": ":1}"}})
    _merge_tool_delta(calls, {"id": "y", "function": {"name": "g", "arguments": "{}"}})
    assert [c["function"]["name"] for c in calls] == ["f", "g"]
    assert json.loads(calls[0]["function"]["arguments"]) == {"a": 1}


def test_rate_limiter():
    window = SlidingWindow(2, 60)
    assert [window.allow("ip") for _ in range(3)] == [True, True, False]
    assert window.allow("other")


def mock_http(monkeypatch, handler):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(llm_module, "_http", client)
    monkeypatch.setattr(LLM, "_record", lambda self, **kw: None)


def sse(*events):
    return "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"


def test_falls_back_when_rate_limited(monkeypatch):
    def handler(request):
        if request.url.host == "a":
            return httpx.Response(429, text="quota")
        return httpx.Response(200, text=sse({"choices": [{"delta": {"content": "hi"}}]}))

    mock_http(monkeypatch, handler)
    llm = LLM(providers=[Provider("a", "http://a", "m"), Provider("b", "http://b", "m")])
    items = list(llm.stream([], task="t"))
    assert items[0] == "hi" and isinstance(items[-1], LLMResult) and items[-1].provider == "b"


def test_does_not_switch_provider_mid_answer(monkeypatch):
    broken = sse({"choices": [{"delta": {"content": "half"}}]}, {"error": "boom"})
    mock_http(monkeypatch, lambda request: httpx.Response(200, text=broken))
    llm = LLM(providers=[Provider("a", "http://a", "m"), Provider("b", "http://b", "m")])
    with pytest.raises(LLMError, match="mid-reply"):
        list(llm.stream([], task="t"))


def test_structured_repairs_once(monkeypatch):
    replies = iter(["not json", '{"skills": ["SQL"]}'])
    monkeypatch.setattr(LLM, "complete", lambda self, m, **kw: LLMResult(next(replies)))
    assert LLM(providers=[]).structured("s", "u", Profile, task="t").skills == ["SQL"]


@pytest.mark.parametrize(
    ("expected", "accept", "answer", "correct"),
    [
        ("40,000", ["forty thousand"], "About forty\u202fthousand claims [1]", True),
        ("38 percent", [], "It shrank by 38%.", True),
        ("four", ["4"], "Coordinated 14 people", False),
        (None, [], "The CV doesn\u2019t mention that.", True),
        (None, [], "They earn 90k.", False),
    ],
)
def test_evaluation_scoring(expected, accept, answer, correct):
    assert is_correct({"expected": expected, "accept": accept}, answer) is correct


def test_providers_need_a_key_and_a_model(monkeypatch):
    settings = llm_module.get_settings().model_copy(
        update={"llm_providers": "gemini,groq,ollama", "gemini_api_key": "k", "gemini_model": "",
                "groq_api_key": "k", "groq_model": "m", "ollama_model": ""}
    )  # fmt: skip
    monkeypatch.setattr(llm_module, "get_settings", lambda: settings)
    assert [p.name for p in llm_module.configured_providers()] == ["groq"]
