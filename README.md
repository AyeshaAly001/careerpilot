# CareerPilot

An AI career assistant that reads your CV, matches it to jobs with verified evidence, runs mock interviews, and plans what to learn next.

It runs on Gemini, Groq, OpenRouter or a local Ollama model, and moves to the next provider if one is unavailable.

![Job match report showing which requirements the CV supports, with quoted evidence](docs/images/job-match.png)

- **CV intelligence:** PDF to structured profile, with chat that cites the lines it used
- **Job match:** requirement-by-requirement evidence, a score computed in code, CV edits
- **Interviews:** technical or HR, follow-up questions, rubric scoring
- **Career mentor:** a tool-calling agent with memory you can inspect
- **Roadmap:** weekly tasks built from your skill gaps
- **Evaluation:** measured retrieval and answer quality, plus per-user model usage

| Dashboard | CV chat with sources |
| --- | --- |
| ![Dashboard with progress and the next step](docs/images/dashboard.png) | ![CV profile beside a chat answer that cites its source](docs/images/cv-chat.png) |
| **Mock interview** | **Career mentor** |
| ![Interview answer scored for relevance, depth and clarity](docs/images/interview.png) | ![Mentor conversation using job match results](docs/images/mentor.png) |

Screenshots use a fictional CV.

See [docs/architecture.md](docs/architecture.md) for the diagram, decisions, guardrails and limitations.

## Run it

You need Node 20+, [uv](https://docs.astral.sh/uv/), and either a free API key or [Ollama](https://ollama.com).

```bash
cd backend
cp .env.example .env          # add a key, or set OLLAMA_MODEL to a model you have pulled
uv sync
uv run uvicorn app.main:app --port 8000
```

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Open http://localhost:3000 and choose **Start demo**. The first start downloads two small embedding models.

With Ollama, start the server with `OLLAMA_CONTEXT_LENGTH=16384`. Its default context can silently cut off long CVs.

## Accounts

Guest sessions work without setup. For accounts, create a Supabase project and set `SUPABASE_URL` and `DATABASE_URL` in `backend/.env`, plus both `NEXT_PUBLIC_SUPABASE_*` values in `frontend/.env.local`. The backend creates its tables and turns on row level security, so the public key cannot read them.

## Test and evaluate

```bash
cd backend
uv run pytest
uv run python -m app.evaluation.run retrieval
uv run python -m app.evaluation.run answers --provider gemini
uv run python -m app.evaluation.run answers --provider ollama
```

The dataset has 60 questions about three fictional CVs: 45 answerable and 15 that the CV cannot answer.

Retrieval over the 45 answerable questions: how often the passage containing the answer is ranked first, or in the top 3 or 5.

| Method | Top 1 | Top 3 | Top 5 | MRR |
| --- | --- | --- | --- | --- |
| Keyword (BM25) | 67% | 76% | 78% | 0.71 |
| Semantic | 76% | 91% | 100% | 0.85 |
| Hybrid | 82% | 96% | 100% | 0.89 |
| Hybrid with reranking | 87% | 98% | 100% | 0.92 |

The CVs are short, so a top 5 result covers much of the document; top 1 and MRR say more. With 45 questions, one question is worth about 2 points, so small differences are not conclusive. Reranking takes about 1.1 s per question on an Intel laptop CPU, against 0.04 s for hybrid search alone.

Answers from three providers over the same 60 questions, 45 answerable from the CV and 15 not:

| Provider | Completed | Correct | Right source cited | Correct refusals | Median time |
| --- | --- | --- | --- | --- | --- |
| Gemini | 60 of 60 | 45 of 45 | 45 of 45 | 15 of 15 | 3.3 s |
| Groq | 37 of 60 | 30 of 30 | 30 of 30 | 7 of 7 | 2.1 s |
| Ollama (small local model) | 60 of 60 | 41 of 45 | 40 of 45 | 15 of 15 | 6.7 s |

Groq stopped early because its free tier reached 100 requests for the day, so its row covers fewer questions.

**These scores are optimistic.** The prompt was tuned on the same questions, and a perfect score mostly means the set is too easy to separate the stronger models. Scoring looks for an expected phrase, or a listed equivalent such as "forty thousand" for "40,000". It can miss a correct paraphrase or accept a partly wrong answer.

The runs also found real bugs:

- The local model repeated a sample answer from the prompt as if it were a fact about the CV. The prompt no longer contains one.
- It sometimes replied with only a source number. Those replies are now retried. Together with prompt changes, this took it from 62% to 91% correct.
- The Groq model cites sources as `【1】`, so its citations were being lost. Both styles are now read.

Runs are saved to `datasets/results/` and shown on the Evaluation page.

## Deploy

- **Frontend:** import `frontend/` into Vercel and set the `NEXT_PUBLIC_*` variables.
- **Backend:** build `backend/Dockerfile` from the repository root. Allow about 2 GB of memory for the embedding models. Set `DATABASE_URL`, `DEMO_SECRET`, `CORS_ORIGINS` and at least one provider key, and set `OLLAMA_ENABLED=false`.

Free tiers change and may use prompts for training. Check each provider's terms before accepting real CVs.
