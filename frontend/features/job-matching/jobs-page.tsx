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
  StatusLabel,
  inputClass,
} from "@/components/ui";
import { post, remove, useAction, useResource } from "@/lib/api";
import type { Job } from "@/lib/types";

function Report({ job, onDelete }: { job: Job; onDelete: () => void }) {
  const { requirements, summary, cv_edits } = job.report;
  return (
    <article className="space-y-8">
      <header className="space-y-4">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-xl font-semibold tracking-tight">{job.title}</h2>
            {job.company && <p className="text-muted">{job.company}</p>}
          </div>
          <DeleteButton label="Delete this match" onDelete={onDelete} />
        </div>
        <div className="max-w-sm space-y-2">
          <p>
            <span className="text-4xl font-semibold tabular-nums">{job.score}%</span>{" "}
            <span className="text-muted">match</span>
          </p>
          <Meter value={job.score} label="Match score" />
        </div>
        <p className="max-w-prose">{summary}</p>
      </header>
      <section className="space-y-4">
        <h3 className="text-lg font-semibold">Requirements</h3>
        <ul className="space-y-4">
          {requirements.map((r, i) => (
            <li key={i} className="grid gap-1 sm:grid-cols-[7rem_minmax(0,1fr)] sm:gap-4">
              <StatusLabel status={r.status} />
              <div>
                <p>
                  <span className="font-medium">{r.skill}</span>{" "}
                  <span className="text-sm text-muted">{r.importance}</span>
                </p>
                {r.evidence && <p className="text-sm text-muted">“{r.evidence}”</p>}
                {r.unverified && (
                  <p className="text-sm text-muted">
                    {r.status === "missing"
                      ? "The AI suggested a match, but your CV doesn't mention this."
                      : "A best guess. Your CV doesn't mention this directly."}
                  </p>
                )}
              </div>
            </li>
          ))}
        </ul>
        <p className="max-w-prose text-sm text-muted">
          Required skills count double and partial matches count half. Named
          skills only count if your CV mentions them.
        </p>
      </section>
      {cv_edits.length > 0 && (
        <section className="space-y-4">
          <div className="space-y-1">
            <h3 className="text-lg font-semibold">Suggested CV edits</h3>
            <p className="max-w-prose text-muted">
              Written by AI. Only use wording that is true for you.
            </p>
          </div>
          <ul className="space-y-6">
            {cv_edits.map((e, i) => (
              <li key={i} className="max-w-prose space-y-1">
                <p className="font-medium">{e.section}</p>
                <p className="text-muted">Now: {e.current}</p>
                <p>Try: {e.suggested}</p>
                <p className="text-sm text-muted">{e.reason}</p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </article>
  );
}

export function JobsPage() {
  const { data: jobs, setData, error, reload } = useResource<Job[]>("/jobs");
  const [selected, setSelected] = useState<string>();
  const [description, setDescription] = useState("");
  const create = useAction();
  const deletion = useAction();
  const job = jobs?.find((j) => j.id === selected) ?? jobs?.[0];

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void create.run(async () => {
      const created = await post<Job>("/jobs", { description });
      setData((all) => [created, ...(all ?? [])]);
      setSelected(created.id);
      setDescription("");
    });
  };

  return (
    <>
      <PageHeader
        title="Job match"
        description="Paste a job description to see which requirements your CV supports."
      />
      <div className="grid items-start gap-8 lg:grid-cols-[20rem_minmax(0,1fr)]">
        <div className="space-y-8">
          <form onSubmit={submit} className="space-y-4">
            <Field label="Job description" hint="At least 80 characters">
              <textarea
                required
                minLength={80}
                maxLength={15000}
                rows={8}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className={inputClass}
              />
            </Field>
            <Button pending={create.pending}>
              {create.pending ? "Comparing with your CV" : "Check my match"}
            </Button>
            <ErrorNote>{create.error}</ErrorNote>
          </form>
          {!!jobs?.length && (
            <nav aria-label="Analysed jobs">
              <h2 className="mb-2 font-semibold">Analysed jobs</h2>
              <ul>
                {jobs.map((j) => (
                  <li key={j.id}>
                    <button
                      type="button"
                      aria-current={j.id === job?.id}
                      onClick={() => setSelected(j.id)}
                      className={`flex min-h-11 w-full items-center justify-between gap-4 text-left text-sm hover:text-accent ${j.id === job?.id ? "font-medium text-accent" : ""}`}
                    >
                      <span className="truncate">{j.title}</span>
                      <span className="tabular-nums">{j.score}%</span>
                    </button>
                  </li>
                ))}
              </ul>
            </nav>
          )}
        </div>
        <div className="space-y-4">
          <ErrorNote onRetry={error ? reload : undefined}>{error ?? deletion.error}</ErrorNote>
          {!jobs && !error && <Loading />}
          {jobs?.length === 0 && (
            <p className="max-w-prose text-muted">
              Your report will show a match score, evidence from your CV for each requirement, and
              wording you could improve.
            </p>
          )}
          {job && (
            <Report
              job={job}
              onDelete={() =>
                void deletion.run(async () => {
                  await remove(`/jobs/${job.id}`);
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
