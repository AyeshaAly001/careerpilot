# Architecture

```mermaid
flowchart TD
    UI[Next.js frontend] -->|Bearer token, SSE| API[FastAPI routes]
    API --> CV[CV service]
    API --> JOB[Job matching]
    API --> INT[Interviews]
    API --> ROAD[Roadmaps]
    API --> AGENT[Career mentor]
    AGENT -->|tool calls| TOOLS[Tool registry]
    TOOLS --> RAG & ROAD & MEM[Long-term memory]
    CV & JOB --> RAG[Hybrid retrieval]
    CV & JOB & INT & ROAD & AGENT --> LLM[LLM router]
    LLM --> G[Gemini] & Q[Groq] & O[OpenRouter] & L[Ollama]
    RAG --> CH[(ChromaDB)]
    API --> DB[(PostgreSQL or SQLite)]
```

## Decisions

**Plain Python instead of LangChain.** The retrieval pipeline and agent loop are short, and direct control makes fallback, citation checks and tool limits easy to see and test.

**One provider protocol.** All four providers accept OpenAI-style chat completions, so a provider is a URL, a key and a model. A rate limit or outage moves to the next provider, but only before any text has been shown.

**The model reads, code decides.** The LLM proposes a status and a quote for each job requirement. Code checks that the quote is in the CV, downgrades claims that fail, and computes the score. Interview scores are aggregated in code too.

**SQL is the source of truth for chunks.** ChromaDB holds only vectors and is rebuilt on demand, so losing its disk loses nothing.

**The mentor coordinates; it does not do the work.** It gets six tools over the same services the pages use, with at most four rounds per message. The last round offers no tools, which forces a reply.

**Memory is explicit.** The mentor saves a fact with a tool call. The user can see and delete every fact.

**Synchronous code.** Embedding is CPU-bound and the database driver is blocking, so requests run on FastAPI's thread pool.

## Guardrails

| Risk | Control |
| --- | --- |
| Invented skills or employers in a profile | Dropped unless they appear in the CV text, and listed to the user |
| Invented evidence for a job match | The quote must be in the CV and mention the skill. A named skill the CV never mentions counts as missing; a general one is capped at partial and flagged |
| Interview coaching that invents experience | The model gives advice, not sample answers; first-person text is dropped |
| Citations to nothing | Markers outside the source list are removed |
| Questions the CV cannot answer | Fixed refusal, measured by the evaluation set |
| Invented learning links | The model never supplies URLs; the app links to a search |
| Instructions hidden in a CV or job post | Prompts mark them as data, and code checks the claims that matter |
| Reaching another user's data | Every lookup is filtered by owner, and tools take the user from the session |

## Limitations

- Prompt injection is reduced, not solved.
- Evidence is matched by words, so a synonym such as "K8s" for Kubernetes is missed.
- Checking that a skill name appears in the CV does not prove proficiency.
- Scanned PDFs are not supported (no OCR).
- The demo rate limit is held in memory, so it assumes one backend instance. It also trusts the proxy's forwarded address, which a caller may be able to fake.
- Tables are created at startup. Add a migration tool before changing the schema of a live database.
- CV analysis runs in the web process. A restart mid-analysis leaves that CV processing; upload it again.
