"use client";

import { type FormEvent, useState } from "react";
import {
  Button,
  DeleteButton,
  ErrorNote,
  Field,
  Loading,
  Meter,
  PageHeader,
  inputClass,
} from "@/components/ui";
import { post, remove, useAction, useResource } from "@/lib/api";
import type { Interview, Job, Turn } from "@/lib/types";

const KIND = { technical: "Technical", hr: "HR" };

function Setup({ onStart }: { onStart: (interview: Interview) => void }) {
  const jobs = useResource<Job[]>("/jobs");
  const [jobId, setJobId] = useState("");
  const { pending, error, run } = useAction();

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void run(async () =>
      onStart(
        await post<Interview>("/interviews", {
          kind: form.get("kind"),
          role: form.get("role") ?? "",
          job_id: jobId || null,
          questions: Number(form.get("questions")),
        }),
      ),
    );
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <h2 className="text-lg font-semibold">New interview</h2>
      <Field label="Type">
        <select name="kind" className={inputClass}>
          <option value="technical">Technical</option>
          <option value="hr">HR</option>
        </select>
      </Field>
      {!!jobs.data?.length && (
        <Field label="Based on">
          <select value={jobId} onChange={(e) => setJobId(e.target.value)} className={inputClass}>
            <option value="">A role I type in</option>
            {jobs.data.map((j) => (
              <option key={j.id} value={j.id}>
                {j.title}
              </option>
            ))}
          </select>
        </Field>
      )}
      {!jobId && (
        <Field label="Role">
          <input
            name="role"
            required
            maxLength={120}
            placeholder="Machine learning engineer"
            className={inputClass}
          />
        </Field>
      )}
      <Field label="Questions">
        <select name="questions" defaultValue="5" className={inputClass}>
          {[3, 5, 8].map((n) => (
            <option key={n}>{n}</option>
          ))}
        </select>
      </Field>
      <Button pending={pending}>{pending ? "Preparing questions" : "Start interview"}</Button>
      <ErrorNote>{error}</ErrorNote>
    </form>
  );
}

function AnsweredTurn({ turn }: { turn: Turn }) {
  const e = turn.evaluation!;
  return (
    <li className="max-w-prose space-y-3">
      <p className="font-medium">{turn.question}</p>
      <p className="whitespace-pre-wrap text-muted">{turn.answer}</p>
      <div className="space-y-2 rounded-md bg-accent-soft p-4">
        <p className="text-sm font-medium tabular-nums">
          Relevance {e.relevance}/5, depth {e.depth}/5, clarity {e.clarity}/5
        </p>
        <p>{e.feedback}</p>
        {e.advice && (
          <p>
            <span className="font-medium">To strengthen it: </span>
            {e.advice}
          </p>
        )}
      </div>
    </li>
  );
}

function Session({
  interview,
  onChange,
  onDelete,
}: {
  interview: Interview;
  onChange: (interview: Interview) => void;
  onDelete: () => void;
}) {
  const [answer, setAnswer] = useState("");
  const { pending, error, run } = useAction();
  const { report, turns, total } = interview;
  const answered = turns.filter((t) => t.evaluation);
  const current = interview.status === "active" ? turns.find((t) => !t.evaluation) : undefined;
  const url = `/interviews/${interview.id}`;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      onChange(await post<Interview>(`${url}/answer`, { answer }));
      setAnswer("");
    });
  };
  const finish = () => void run(async () => onChange(await post<Interview>(`${url}/finish`)));

  return (
    <article className="space-y-8">
      <header className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">{interview.role}</h2>
          <p className="text-muted">
            {KIND[interview.kind]} interview, {answered.length} of {total} answered
          </p>
        </div>
        <DeleteButton label="Delete this interview" onDelete={onDelete} />
      </header>
      {report && (
        <section className="space-y-6">
          <div className="max-w-sm space-y-2">
            <p>
              <span className="text-4xl font-semibold tabular-nums">{report.overall}</span>{" "}
              <span className="text-muted">out of 100</span>
            </p>
            <Meter value={report.overall} label="Interview score" />
            <p className="text-sm text-muted tabular-nums first-letter:uppercase">
              {Object.entries(report.rubric)
                .map(([name, value]) => `${name} ${value}/5`)
                .join(", ")}
            </p>
          </div>
          <p className="max-w-prose">{report.summary}</p>
          <div className="grid gap-6 sm:grid-cols-2">
            {[
              ["What worked", report.strengths] as const,
              ["What to improve", report.improvements] as const,
            ].map(([title, items]) => (
              <div key={title} className="space-y-2">
                <h3 className="font-semibold">{title}</h3>
                <ul className="list-disc space-y-1 pl-5">
                  {items.map((item, i) => (
                    <li key={i}>{item}</li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </section>
      )}
      {answered.length > 0 && (
        <ol className="space-y-8">
          {answered.map((t, i) => (
            <AnsweredTurn key={i} turn={t} />
          ))}
        </ol>
      )}
      {current && (
        <form onSubmit={submit} className="max-w-prose space-y-4">
          <p className="text-lg font-medium" aria-live="polite">
            {current.follow_up && <span className="text-muted">Follow-up: </span>}
            {current.question}
          </p>
          <Field label="Your answer">
            <textarea
              required
              rows={6}
              maxLength={5000}
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
              className={inputClass}
            />
          </Field>
          <div className="flex flex-wrap gap-2">
            <Button pending={pending}>Submit answer</Button>
            {answered.length > 0 && (
              <Button type="button" variant="secondary" disabled={pending} onClick={finish}>
                End and see report
              </Button>
            )}
          </div>
        </form>
      )}
      {interview.status === "active" && !current && (
        <Button pending={pending} onClick={finish}>
          See my report
        </Button>
      )}
      <ErrorNote>{error}</ErrorNote>
    </article>
  );
}

export function InterviewsPage() {
  const { data: interviews, setData, error, reload } = useResource<Interview[]>("/interviews");
  const [selected, setSelected] = useState<string>();
  const deletion = useAction();
  const current = interviews?.find((i) => i.id === selected) ?? interviews?.[0];

  return (
    <>
      <PageHeader
        title="Interviews"
        description="Practise with questions based on your CV, then see how each answer scored."
      />
      <div className="grid items-start gap-8 lg:grid-cols-[20rem_minmax(0,1fr)]">
        <div className="space-y-8">
          <Setup
            onStart={(created) => {
              setData((all) => [created, ...(all ?? [])]);
              setSelected(created.id);
            }}
          />
          {!!interviews?.length && (
            <nav aria-label="Past interviews">
              <h2 className="mb-2 font-semibold">Your interviews</h2>
              <ul>
                {interviews.map((i) => (
                  <li key={i.id}>
                    <button
                      type="button"
                      aria-current={i.id === current?.id}
                      onClick={() => setSelected(i.id)}
                      className={`flex min-h-11 w-full items-center justify-between gap-4 text-left text-sm hover:text-accent ${i.id === current?.id ? "font-medium text-accent" : ""}`}
                    >
                      <span className="truncate">
                        {i.role}, {KIND[i.kind]}
                      </span>
                      <span className="tabular-nums">{i.report?.overall ?? "Open"}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </nav>
          )}
        </div>
        <div className="space-y-4">
          <ErrorNote onRetry={error ? reload : undefined}>{error ?? deletion.error}</ErrorNote>
          {!interviews && !error && <Loading />}
          {interviews?.length === 0 && (
            <p className="max-w-prose text-muted">
              Answers are scored for relevance, depth and clarity. A thin answer may get one
              follow-up, as it would in a real interview.
            </p>
          )}
          {current && (
            <Session
              key={current.id}
              interview={current}
              onChange={(next) =>
                setData((all) => all?.map((i) => (i.id === next.id ? next : i)))
              }
              onDelete={() =>
                void deletion.run(async () => {
                  await remove(`/interviews/${current.id}`);
                  await reload();
                })
              }
            />
          )}
        </div>
      </div>
    </>
  );
}
