"use client";

import { CircleAlert, Upload } from "lucide-react";
import { type ReactNode, useEffect, useRef } from "react";
import { Button, DeleteButton, Empty, ErrorNote, Loading, PageHeader } from "@/components/ui";
import { Chat } from "@/features/career-chat/chat";
import { api, post, remove, useAction, useResource } from "@/lib/api";
import type { CV, Profile } from "@/lib/types";

function UploadButton({ label, onUploaded }: { label: string; onUploaded: (cv: CV) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const { pending, error, run } = useAction();
  return (
    <div className="space-y-2">
      <input
        ref={input}
        type="file"
        accept="application/pdf,.pdf"
        className="hidden"
        aria-label="CV as PDF"
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (!file) return;
          const body = new FormData();
          body.append("file", file);
          void run(async () => onUploaded(await api<CV>("/cv", { method: "POST", body })));
        }}
      />
      <Button pending={pending} onClick={() => input.current?.click()}>
        {!pending && <Upload size={16} aria-hidden />}
        {label}
      </Button>
      <ErrorNote>{error}</ErrorNote>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-4">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function ProfileView({ profile }: { profile: Profile }) {
  return (
    <div className="space-y-8">
      <div className="space-y-2">
        <p className="text-xl font-semibold tracking-tight">{profile.name || "Your profile"}</p>
        {profile.headline && <p className="font-medium text-muted">{profile.headline}</p>}
        <p className="max-w-prose">{profile.summary}</p>
      </div>
      {profile.weaknesses.length > 0 && (
        <Section title="Worth improving">
          <ul className="space-y-4">
            {profile.weaknesses.map((w, i) => (
              <li key={i} className="flex gap-3">
                <CircleAlert size={16} className="mt-1 shrink-0 text-warn" aria-hidden />
                <div className="max-w-prose">
                  <p className="font-medium">
                    {w.area}: {w.issue}
                  </p>
                  <p className="text-muted">{w.suggestion}</p>
                </div>
              </li>
            ))}
          </ul>
        </Section>
      )}
      {profile.skills.length > 0 && (
        <Section title="Skills">
          <ul className="flex flex-wrap gap-2">
            {profile.skills.map((s) => (
              <li key={s} className="rounded-sm bg-accent-soft px-2 py-1 text-sm">
                {s}
              </li>
            ))}
          </ul>
        </Section>
      )}
      {profile.experience.length > 0 && (
        <Section title="Experience">
          {profile.experience.map((e, i) => (
            <div key={i} className="space-y-1">
              <h3 className="font-medium">{[e.title, e.company].filter(Boolean).join(", ")}</h3>
              <p className="text-sm text-muted">{e.period}</p>
              <ul className="max-w-prose list-disc space-y-1 pl-5">
                {e.highlights.map((h, j) => (
                  <li key={j}>{h}</li>
                ))}
              </ul>
            </div>
          ))}
        </Section>
      )}
      {profile.projects.length > 0 && (
        <Section title="Projects">
          {profile.projects.map((p, i) => (
            <div key={i} className="max-w-prose space-y-1">
              <h3 className="font-medium">{p.name}</h3>
              <p>{p.description}</p>
              <p className="text-sm text-muted">{p.technologies.join(", ")}</p>
            </div>
          ))}
        </Section>
      )}
      {profile.education.length > 0 && (
        <Section title="Education">
          {profile.education.map((e, i) => (
            <div key={i}>
              <h3 className="font-medium">{e.qualification}</h3>
              <p className="text-sm text-muted">
                {[e.institution, e.period].filter(Boolean).join(", ")}
              </p>
            </div>
          ))}
        </Section>
      )}
      {profile.removed_claims.length > 0 && (
        <p className="max-w-prose text-sm text-muted">
          Left out because they don&apos;t appear in your CV: {profile.removed_claims.join(", ")}.
        </p>
      )}
    </div>
  );
}

export function CVPage() {
  const { data: cv, setData, error, reload } = useResource<CV | null>("/cv");
  const action = useAction();
  const processing = cv?.status === "processing";

  useEffect(() => {
    if (!processing) return;
    const timer = setInterval(() => void reload(), 2500);
    return () => clearInterval(timer);
  }, [processing, reload]);

  if (cv === undefined)
    return error ? <ErrorNote onRetry={reload}>{error}</ErrorNote> : <Loading />;
  if (cv === null)
    return (
      <Empty
        title="Upload your CV"
        action={<UploadButton label="Choose a PDF" onUploaded={setData} />}
      >
        CareerPilot reads your experience, skills and projects from it. PDF up to 5 MB, with
        selectable text.
      </Empty>
    );
  return (
    <>
      <PageHeader
        title="My CV"
        description={cv.filename}
        action={
          <div className="flex gap-2">
            <UploadButton label="Upload new CV" onUploaded={setData} />
            <DeleteButton
              label="Delete this CV"
              onDelete={() =>
                void action.run(async () => {
                  await remove(`/cv/${cv.id}`);
                  await reload();
                })
              }
            />
          </div>
        }
      />
      <ErrorNote>{action.error}</ErrorNote>
      {processing && <Loading label="Reading your CV. This can take a minute." />}
      {cv.status === "failed" && (
        <ErrorNote
          onRetry={() =>
            void action.run(async () => setData(await post<CV>(`/cv/${cv.id}/retry`)))
          }
        >
          {cv.error}
        </ErrorNote>
      )}
      {cv.profile && (
        <div className="grid items-start gap-8 xl:grid-cols-2">
          <ProfileView profile={cv.profile} />
          <section className="space-y-4 xl:sticky xl:top-8">
            <h2 className="text-lg font-semibold">Ask your CV</h2>
            <Chat
              key={cv.id}
              kind="cv"
              conversationId={null}
              placeholder="Ask about your CV"
              suggestions={[
                "What are my strongest achievements?",
                "Which projects used Python?",
                "What leadership experience do I have?",
              ]}
            />
          </section>
        </div>
      )}
    </>
  );
}
