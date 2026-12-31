"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { ErrorNote, Loading, PageHeader, buttonClass } from "@/components/ui";
import { useResource } from "@/lib/api";
import type { CV, Interview, Job, Roadmap } from "@/lib/types";

function Stat({ label, value, detail, href }: Record<"label" | "value" | "detail" | "href", string>) {
  return (
    <Link
      href={href}
      className="space-y-2 rounded-lg border border-line bg-surface p-5 transition-colors hover:border-accent"
    >
      <p className="text-sm text-muted">{label}</p>
      <p className="text-3xl font-semibold tracking-tight tabular-nums">{value}</p>
      <p className="truncate text-sm text-muted">{detail}</p>
    </Link>
  );
}

/** The single most useful next action, in the order the product is meant to be used. */
function nextStep(cv: CV | null, jobs: Job[], interviews: Interview[], roadmaps: Roadmap[]) {
  if (!cv) return ["Upload your CV", "Everything else builds on it.", "/cv"];
  if (cv.status !== "ready") return ["Check on your CV", "It hasn't finished processing.", "/cv"];
  if (!jobs.length)
    return ["Match your CV to a job", "Paste a description of a role you want.", "/jobs"];
  if (!interviews.some((i) => i.report))
    return ["Practise an interview", `Rehearse for ${jobs[0].title}.`, "/interviews"];
  if (!roadmaps.length)
    return ["Plan what to learn", "Turn your skill gaps into weekly tasks.", "/roadmap"];
  return ["Talk to your mentor", "Review your progress and decide what's next.", "/mentor"];
}

export function Dashboard() {
  const cv = useResource<CV | null>("/cv");
  const jobs = useResource<Job[]>("/jobs");
  const interviews = useResource<Interview[]>("/interviews");
  const roadmaps = useResource<Roadmap[]>("/roadmaps");
  const all = [cv, jobs, interviews, roadmaps];
  const error = all.find((r) => r.error)?.error;

  if (error)
    return <ErrorNote onRetry={() => all.forEach((r) => void r.reload())}>{error}</ErrorNote>;
  if (cv.data === undefined || !jobs.data || !interviews.data || !roadmaps.data) return <Loading />;

  const [title, text, href] = nextStep(cv.data, jobs.data, interviews.data, roadmaps.data);
  const best = jobs.data.reduce<Job | undefined>((a, b) => (a && a.score >= b.score ? a : b), undefined);
  const lastInterview = interviews.data.find((i) => i.report);
  const roadmap = roadmaps.data[0];
  const profile = cv.data?.profile;
  const gaps = new Map<string, number>();
  for (const job of jobs.data)
    for (const r of job.report.requirements)
      if (r.status === "missing") gaps.set(r.skill, (gaps.get(r.skill) ?? 0) + 1);
  const topGaps = [...gaps].sort((a, b) => b[1] - a[1]).slice(0, 6);

  return (
    <>
      <PageHeader
        title={profile?.name || "Dashboard"}
        description={profile?.headline || undefined}
      />
      <div className="space-y-12">
        <section className="flex flex-wrap items-center justify-between gap-4 rounded-lg bg-accent-soft p-6">
          <div className="space-y-1">
            <h2 className="text-lg font-semibold">{title}</h2>
            <p className="text-muted">{text}</p>
          </div>
          <Link href={href} className={buttonClass()}>
            Continue
            <ArrowRight size={16} aria-hidden />
          </Link>
        </section>
        <section aria-label="Progress" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Stat
            label="Skills on your CV"
            value={profile ? String(profile.skills.length) : "None"}
            detail={cv.data?.filename ?? "No CV yet"}
            href="/cv"
          />
          <Stat
            label="Best job match"
            value={best ? `${best.score}%` : "None"}
            detail={best?.title ?? "No jobs analysed"}
            href="/jobs"
          />
          <Stat
            label="Latest interview"
            value={lastInterview ? String(lastInterview.report!.overall) : "None"}
            detail={lastInterview?.role ?? "No interviews finished"}
            href="/interviews"
          />
          <Stat
            label="Roadmap progress"
            value={roadmap ? `${roadmap.progress}%` : "None"}
            detail={roadmap?.goal ?? "No roadmap yet"}
            href="/roadmap"
          />
        </section>
        <div className="grid gap-8 lg:grid-cols-2">
          <section className="space-y-4">
            <h2 className="text-lg font-semibold">Skills to build</h2>
            {topGaps.length ? (
              <ul className="space-y-2">
                {topGaps.map(([skill, count]) => (
                  <li key={skill} className="flex justify-between gap-4">
                    <span>{skill}</span>
                    <span className="shrink-0 text-muted tabular-nums">
                      {count} {count === 1 ? "job" : "jobs"}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="max-w-prose text-muted">
                Skills missing from your CV appear here once you check a job.
              </p>
            )}
          </section>
          {!!profile?.weaknesses.length && (
            <section className="space-y-4">
              <h2 className="text-lg font-semibold">Improve your CV</h2>
              <ul className="space-y-3">
                {profile.weaknesses.slice(0, 3).map((w, i) => (
                  <li key={i} className="max-w-prose">
                    {w.suggestion}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </div>
    </>
  );
}
