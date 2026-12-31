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
import { api, post, remove, useAction, useResource } from "@/lib/api";
import type { Job, Roadmap } from "@/lib/types";

export function RoadmapPage() {
  const { data: roadmaps, setData, error, reload } = useResource<Roadmap[]>("/roadmaps");
  const jobs = useResource<Job[]>("/jobs");
  const [selected, setSelected] = useState<string>();
  const create = useAction();
  const change = useAction();
  const roadmap = roadmaps?.find((r) => r.id === selected) ?? roadmaps?.[0];

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    void create.run(async () => {
      const created = await post<Roadmap>("/roadmaps", {
        goal: form.get("goal"),
        weeks: Number(form.get("weeks")),
        job_id: form.get("job") || null,
      });
      setData((all) => [created, ...(all ?? [])]);
      setSelected(created.id);
    });
  };

  const toggle = (week: number, task: number, done: boolean) =>
    void change.run(async () => {
      const next = await api<Roadmap>(`/roadmaps/${roadmap!.id}/tasks`, {
        method: "PATCH",
        body: JSON.stringify({ week, task, done }),
      });
      setData((all) => all?.map((r) => (r.id === next.id ? next : r)));
    });

  return (
    <>
      <PageHeader title="Roadmap" description="A weekly plan built around the skills you're missing." />
      <div className="grid items-start gap-8 lg:grid-cols-[20rem_minmax(0,1fr)]">
        <div className="space-y-8">
          <form onSubmit={submit} className="space-y-4">
            <Field label="Goal">
              <input
                name="goal"
                required
                minLength={3}
                maxLength={300}
                placeholder="Deploy models on Kubernetes"
                className={inputClass}
              />
            </Field>
            {!!jobs.data?.length && (
              <Field label="Close the gaps for">
                <select name="job" className={inputClass}>
                  <option value="">No specific job</option>
                  {jobs.data.map((j) => (
                    <option key={j.id} value={j.id}>
                      {j.title}
                    </option>
                  ))}
                </select>
              </Field>
            )}
            <Field label="Length">
              <select name="weeks" defaultValue="4" className={inputClass}>
                {[2, 4, 6, 8, 12].map((n) => (
                  <option key={n} value={n}>
                    {n} weeks
                  </option>
                ))}
              </select>
            </Field>
            <Button pending={create.pending}>
              {create.pending ? "Building your plan" : "Create roadmap"}
            </Button>
            <ErrorNote>{create.error}</ErrorNote>
          </form>
          {(roadmaps?.length ?? 0) > 1 && (
            <nav aria-label="Roadmaps">
              <h2 className="mb-2 font-semibold">Your roadmaps</h2>
              <ul>
                {roadmaps!.map((r) => (
                  <li key={r.id}>
                    <button
                      type="button"
                      aria-current={r.id === roadmap?.id}
                      onClick={() => setSelected(r.id)}
                      className={`flex min-h-11 w-full items-center justify-between gap-4 text-left text-sm hover:text-accent ${r.id === roadmap?.id ? "font-medium text-accent" : ""}`}
                    >
                      <span className="truncate">{r.goal}</span>
                      <span className="tabular-nums">{r.progress}%</span>
                    </button>
                  </li>
                ))}
              </ul>
            </nav>
          )}
        </div>
        <div className="space-y-4">
          <ErrorNote onRetry={error ? reload : undefined}>{error ?? change.error}</ErrorNote>
          {!roadmaps && !error && <Loading />}
          {roadmaps?.length === 0 && (
            <p className="max-w-prose text-muted">
              Set a goal to get weekly tasks and resources. Pick an analysed job to focus on what it
              asks for.
            </p>
          )}
          {roadmap && (
            <article className="space-y-8">
              <header className="flex items-start justify-between gap-4">
                <div className="w-full max-w-sm space-y-2">
                  <h2 className="text-xl font-semibold tracking-tight">{roadmap.goal}</h2>
                  <Meter value={roadmap.progress} label="Tasks completed" />
                  <p className="text-sm text-muted tabular-nums">{roadmap.progress}% complete</p>
                </div>
                <DeleteButton
                  label="Delete this roadmap"
                  onDelete={() =>
                    void change.run(async () => {
                      await remove(`/roadmaps/${roadmap.id}`);
                      await reload();
                    })
                  }
                />
              </header>
              <ol className="space-y-8">
                {roadmap.weeks.map((week, w) => (
                  <li key={w} className="grid gap-2 sm:grid-cols-[5rem_minmax(0,1fr)] sm:gap-4">
                    <p className="text-sm font-medium text-muted sm:pt-1">Week {w + 1}</p>
                    <div className="max-w-prose space-y-2">
                      <h3 className="text-lg font-semibold">{week.title}</h3>
                      <p className="text-muted">{week.objective}</p>
                      <ul>
                        {week.tasks.map((task, t) => (
                          <li key={t}>
                            <label className="flex min-h-11 cursor-pointer items-start gap-3 py-2">
                              <input
                                type="checkbox"
                                checked={task.done}
                                disabled={change.pending}
                                onChange={(e) => toggle(w, t, e.target.checked)}
                                className="mt-1 size-4 shrink-0 accent-accent"
                              />
                              <span className={task.done ? "text-muted line-through" : ""}>
                                {task.text}
                              </span>
                            </label>
                          </li>
                        ))}
                      </ul>
                      {week.resources.length > 0 && (
                        <p className="text-sm">
                          <span className="text-muted">Search for: </span>
                          {week.resources.map((r, i) => (
                            <span key={i}>
                              {i > 0 && ", "}
                              <a
                                href={r.url}
                                target="_blank"
                                rel="noreferrer"
                                className="text-accent underline"
                              >
                                {r.title}
                              </a>{" "}
                              <span className="text-muted">({r.kind})</span>
                            </span>
                          ))}
                        </p>
                      )}
                    </div>
                  </li>
                ))}
              </ol>
            </article>
          )}
        </div>
      </div>
    </>
  );
}
