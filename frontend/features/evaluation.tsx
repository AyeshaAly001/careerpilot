"use client";

import type { ReactNode } from "react";
import { ErrorNote, Loading, PageHeader } from "@/components/ui";
import { useResource } from "@/lib/api";
import type { Evaluations, Usage } from "@/lib/types";

const MODES: Record<string, string> = {
  keyword: "Keyword (BM25)",
  dense: "Semantic",
  hybrid: "Hybrid",
  rerank: "Hybrid with reranking",
};

const PROVIDERS: Record<string, string> = {
  gemini: "Gemini",
  groq: "Groq",
  openrouter: "OpenRouter",
  ollama: "Ollama (local)",
};

const percent = (value: number | null) => (value === null ? "n/a" : `${Math.round(value * 100)}%`);
const seconds = (value: number | null) => (value === null ? "n/a" : `${value.toFixed(1)} s`);

function Table({ caption, head, rows }: { caption: string; head: string[]; rows: ReactNode[][] }) {
  return (
    <div className="overflow-x-auto" tabIndex={0} role="region" aria-label={caption}>
      <table className="w-full text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-line text-muted">
            {head.map((h, i) => (
              <th
                key={h}
                scope="col"
                className={`py-3 font-medium whitespace-nowrap ${i ? "pl-6 text-right" : "text-left"}`}
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((cell, j) =>
                j ? (
                  <td key={j} className="py-3 pl-6 text-right whitespace-nowrap tabular-nums">
                    {cell}
                  </td>
                ) : (
                  <th key={j} scope="row" className="py-3 text-left font-medium">
                    {cell}
                  </th>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Section({ title, note, children }: { title: string; note: string; children: ReactNode }) {
  return (
    <section className="space-y-4">
      <div className="space-y-1">
        <h2 className="text-lg font-semibold">{title}</h2>
        <p className="max-w-prose text-muted">{note}</p>
      </div>
      {children}
    </section>
  );
}

export function EvaluationPage() {
  const evals = useResource<Evaluations>("/evaluations");
  const usage = useResource<Usage[]>("/usage");
  const error = evals.error ?? usage.error;

  if (error)
    return (
      <ErrorNote
        onRetry={() => {
          void evals.reload();
          void usage.reload();
        }}
      >
        {error}
      </ErrorNote>
    );
  if (!evals.data || !usage.data) return <Loading />;
  const { retrieval, answers } = evals.data;

  return (
    <>
      <PageHeader
        title="Evaluation"
        description="Measured on a fixed set of questions about three fictional CVs."
      />
      <div className="space-y-12">
        <Section
          title="Finding the right passage"
          note={
            retrieval
              ? `How often the passage holding the answer appears in the first results, over ${retrieval.cases} questions.`
              : "No retrieval run has been recorded yet."
          }
        >
          {retrieval && (
            <Table
              caption="Retrieval quality by method"
              head={["Method", "Top 1", "Top 3", "Top 5", "MRR", "Median time"]}
              rows={Object.keys(MODES)
                .filter((m) => retrieval.modes[m])
                .map((m) => {
                  const r = retrieval.modes[m];
                  return [
                    MODES[m],
                    percent(r["hit@1"]),
                    percent(r["hit@3"]),
                    percent(r["hit@5"]),
                    r.mrr.toFixed(2),
                    `${Math.round(r.p50_ms)} ms`,
                  ];
                })}
            />
          )}
        </Section>
        <Section
          title="Answering from the CV"
          note={
            answers.length
              ? "Correct refusals are questions the CV can't answer where the model said so instead of guessing."
              : "No model run has been recorded yet."
          }
        >
          {answers.length > 0 && (
            <Table
              caption="Answer quality by provider"
              head={["Provider", "Correct", "Right source cited", "Correct refusals", "Median", "95th percentile", "Cases", "Errors"]}
              rows={answers.map((a) => [
                PROVIDERS[a.provider] ?? a.provider,
                percent(a.answer_accuracy),
                percent(a.citation_accuracy),
                percent(a.correct_refusals),
                seconds(a.p50_seconds),
                seconds(a.p95_seconds),
                a.cases,
                a.errors,
              ])}
            />
          )}
        </Section>
        <Section
          title="Your AI usage"
          note={
            usage.data.length
              ? "Every model call made for you, including failed attempts."
              : "Calls made while you use CareerPilot appear here."
          }
        >
          {usage.data.length > 0 && (
            <Table
              caption="AI usage by task"
              head={["Task", "Provider", "Calls", "Failed", "Average time", "Tokens"]}
              rows={usage.data.map((u) => [
                u.task.replaceAll("_", " "),
                PROVIDERS[u.provider] ?? u.provider,
                u.calls,
                u.errors,
                seconds(u.avg_latency_ms / 1000),
                u.tokens.toLocaleString(),
              ])}
            />
          )}
        </Section>
      </div>
    </>
  );
}
