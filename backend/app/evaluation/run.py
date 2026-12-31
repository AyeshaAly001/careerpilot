"""Evaluate retrieval and grounded answering on the fixed dataset.

    uv run python -m app.evaluation.run retrieval
    uv run python -m app.evaluation.run answers --provider ollama --model qwen2.5:3b-instruct

`expected` is a string the CV contains, so scoring needs no LLM judge. Results land in
datasets/results and are shown on the Evaluation page.
"""

import argparse
import json
import statistics
import time
from dataclasses import replace
from datetime import UTC, datetime

from sqlalchemy import select

from app.agents.chat import answer_from_cv
from app.core.config import get_settings
from app.core.db import SessionLocal, init_db
from app.models.tables import Chunk, LLMCall, User, new_id
from app.rag import engine
from app.services.cvs import add_cv
from app.services.demo import delete_user
from app.services.guardrails import is_refusal, normalize
from app.services.llm import LLM, LLMError, configured_providers

MODES = ("dense", "keyword", "hybrid", "rerank")
DATASETS = get_settings().datasets_dir


def contains(text: str, expected: str) -> bool:
    """Whole-word match, so an expected "4" is not found inside "14"."""
    text = text.replace("%", " percent")
    return bool(expected) and f" {normalize(expected)} " in f" {normalize(text)} "


def is_correct(case: dict, answer: str) -> bool:
    if case["expected"] is None:
        return is_refusal(answer)
    # `accept` lists other ways to write the same fact, such as "forty thousand".
    return any(contains(answer, e) for e in [case["expected"], *case.get("accept", [])])


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def evaluate_retrieval(db, cvs: dict, cases: list[dict]) -> dict:
    cases = [c for c in cases if c["expected"]]
    engine.warm_up()  # keep model loading out of the latency figures
    modes = {}
    for mode in MODES:
        ranks, latencies = [], []
        for case in cases:
            start = time.perf_counter()
            hits = engine.retrieve(db, cvs[case["cv"]].id, case["question"], k=5, mode=mode)
            latencies.append((time.perf_counter() - start) * 1000)
            ranks.append(
                next((i for i, h in enumerate(hits, 1) if contains(h.text, case["expected"])), None)
            )
        modes[mode] = {
            **{f"hit@{k}": sum(bool(r and r <= k) for r in ranks) / len(ranks) for k in (1, 3, 5)},
            "mrr": sum(1 / r for r in ranks if r) / len(ranks),
            "p50_ms": statistics.median(latencies),
        }
        modes[mode] = {k: round(v, 3) for k, v in modes[mode].items()}
    return {"cases": len(cases), "modes": modes}


def rates(rows: list[dict]) -> dict:
    done = [r for r in rows if "error" not in r]
    answerable = [r for r in done if r["expected"]]
    unanswerable = [r for r in done if not r["expected"]]

    def rate(items: list[dict], key: str) -> float | None:
        return round(sum(r[key] for r in items) / len(items), 3) if items else None

    return {
        "errors": len(rows) - len(done),
        "answer_accuracy": rate(answerable, "correct"),
        "citation_accuracy": rate(answerable, "cited"),
        "correct_refusals": rate(unanswerable, "correct"),
    }


def rescore(cases: list[dict]) -> None:
    """Apply the current scoring rules to saved answers, so every model is judged alike."""
    by_id = {c["id"]: c for c in cases}
    for path in sorted((DATASETS / "results").glob("answers-*.json")):
        report = json.loads(path.read_text())
        for row in report["rows"]:
            row.pop("declined", None)
            if "error" not in row:
                row["correct"] = is_correct(by_id[row["id"]], row["answer"])
        report |= rates(report["rows"])
        path.write_text(json.dumps(report, indent=2) + "\n")
        print(path.name, rates(report["rows"]))


def evaluate_answers(
    db, cvs: dict, cases: list[dict], user: User, provider, pause: float = 0
) -> dict:
    llm = LLM(user.id, [provider])
    rows = []
    for case in cases:
        time.sleep(pause)  # before the clock starts, so it does not affect latency
        start = time.perf_counter()
        try:
            events = answer_from_cv(llm, db, cvs[case["cv"]], case["question"], [])
            final = next(data for kind, data in events if kind == "final")
        except LLMError as exc:
            rows.append({**case, "error": str(exc)})
            continue
        answer = final["content"]
        rows.append(
            {
                **case,
                "answer": answer,
                "correct": is_correct(case, answer),
                "cited": any(contains(s["text"], case["expected"] or "") for s in final["sources"]),
                "seconds": round(time.perf_counter() - start, 2),
            }
        )
        print(f"{'ok  ' if rows[-1]['correct'] else 'MISS'} {case['id']}: {answer[:90]!r}")
    first = list(
        db.scalars(select(LLMCall.first_token_ms).where(LLMCall.user_id == user.id, LLMCall.ok))
    )
    first = [f for f in first if f is not None]
    seconds = [r["seconds"] for r in rows if "seconds" in r]
    return {
        "provider": provider.name,
        "model": provider.model,
        "cases": len(cases),
        **rates(rows),
        "p50_seconds": round(percentile(seconds, 0.5), 2) if seconds else None,
        "p95_seconds": round(percentile(seconds, 0.95), 2) if seconds else None,
        "p50_first_token_ms": round(statistics.median(first)) if first else None,
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=["retrieval", "answers", "rescore"])
    parser.add_argument("--provider")
    parser.add_argument("--model")
    parser.add_argument("--limit", type=int, help="quick check: evenly spaced subset, not saved")
    parser.add_argument("--pause", type=float, default=0, help="seconds between questions")
    args = parser.parse_args()

    lines = (DATASETS / "eval" / "cv_questions.jsonl").read_text().splitlines()
    cases = [json.loads(line) for line in lines]
    if args.suite == "rescore":
        rescore(cases)
        return
    if args.limit:
        cases = cases[:: max(1, len(cases) // args.limit)][: args.limit]
    init_db()
    with SessionLocal() as db:
        user = User(id=f"eval-{new_id()}", is_guest=True)
        db.add(user)
        db.commit()
        try:
            cvs = {}
            for name in {c["cv"] for c in cases}:
                text = (DATASETS / "cvs" / f"{name}.txt").read_text()
                cvs[name] = add_cv(db, user.id, name, [text], status="ready")
                query = select(Chunk).where(Chunk.cv_id == cvs[name].id)
                engine.index_chunks(list(db.scalars(query)))
            if args.suite == "retrieval":
                report, filename = evaluate_retrieval(db, cvs, cases), "retrieval.json"
            else:
                providers = configured_providers()
                if args.provider:
                    providers = [p for p in providers if p.name == args.provider]
                if not providers:
                    parser.error("that provider is not configured")
                provider = replace(providers[0], model=args.model or providers[0].model)
                report = evaluate_answers(db, cvs, cases, user, provider, args.pause)
                slug = normalize(provider.model).replace(" ", "-")
                filename = f"answers-{provider.name}-{slug}.json"
        finally:
            delete_user(db, user)
    report["run_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))
    if not args.limit:
        (DATASETS / "results").mkdir(exist_ok=True)
        (DATASETS / "results" / filename).write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
