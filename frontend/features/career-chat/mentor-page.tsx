"use client";

import { useState } from "react";
import { Button, DeleteButton, ErrorNote, PageHeader } from "@/components/ui";
import { remove, useAction, useResource } from "@/lib/api";
import { Chat } from "./chat";

export function MentorPage() {
  const conversations = useResource<{ id: string; title: string }[]>("/conversations?kind=mentor");
  const memories = useResource<{ id: string; content: string }[]>("/memories");
  // `session` remounts the chat; `active` only tracks which entry is highlighted.
  const [session, setSession] = useState<{ key: number; id: string | null }>({ key: 0, id: null });
  const [active, setActive] = useState<string | null>(null);
  const action = useAction();

  const open = (id: string | null) => {
    setSession((s) => ({ key: s.key + 1, id }));
    setActive(id);
  };

  return (
    <>
      <PageHeader
        title="Career mentor"
        description="Knows your CV, job matches, interviews and roadmap, and remembers your goals."
        action={
          <Button variant="secondary" onClick={() => open(null)}>
            New conversation
          </Button>
        }
      />
      <div className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_18rem]">
        <Chat
          key={session.key}
          kind="mentor"
          conversationId={session.id}
          placeholder="Ask about your career"
          suggestions={[
            "What roles suit my experience?",
            "I want to become a senior ML engineer within two years. Where should I start?",
            "Make me a 4 week plan to learn Kubernetes.",
          ]}
          onTurn={(id) => {
            setActive(id);
            void conversations.reload();
            void memories.reload();
          }}
        />
        <div className="space-y-8">
          <ErrorNote>{action.error ?? conversations.error ?? memories.error}</ErrorNote>
          <section className="space-y-2">
            <h2 className="font-semibold">What I remember</h2>
            {memories.data?.length ? (
              <ul>
                {memories.data.map((m) => (
                  <li key={m.id} className="flex items-center justify-between gap-2 text-sm">
                    {m.content}
                    <DeleteButton
                      label="Forget this"
                      onDelete={() =>
                        void action.run(async () => {
                          await remove(`/memories/${m.id}`);
                          await memories.reload();
                        })
                      }
                    />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">
                Nothing yet. Goals and preferences you mention are kept here, and you can remove
                them.
              </p>
            )}
          </section>
          {!!conversations.data?.length && (
            <section className="space-y-2">
              <h2 className="font-semibold">Conversations</h2>
              <ul>
                {conversations.data.map((c) => (
                  <li key={c.id} className="flex items-center gap-2">
                    <button
                      type="button"
                      aria-current={c.id === active}
                      onClick={() => open(c.id)}
                      className={`min-h-11 min-w-0 flex-1 truncate text-left text-sm hover:text-accent ${c.id === active ? "font-medium text-accent" : ""}`}
                    >
                      {c.title}
                    </button>
                    <DeleteButton
                      label="Delete conversation"
                      onDelete={() =>
                        void action.run(async () => {
                          await remove(`/conversations/${c.id}`);
                          if (c.id === active) open(null);
                          await conversations.reload();
                        })
                      }
                    />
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
