"use client";

import { ArrowUp, Wrench } from "lucide-react";
import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ErrorNote, Loading } from "@/components/ui";
import { api, streamChat } from "@/lib/api";
import type { ChatMessage } from "@/lib/types";

const TOOL_LABELS: Record<string, string> = {
  search_cv: "Searched your CV",
  job_matches: "Checked your job matches",
  interview_results: "Checked your interviews",
  roadmap_progress: "Checked your roadmap",
  create_roadmap: "Created a roadmap",
  remember: "Saved to memory",
};

function Reply({ message }: { message: ChatMessage }) {
  const tools = [...new Set(message.tools)].filter((t) => t in TOOL_LABELS);
  return (
    <div className="space-y-3">
      {tools.length > 0 && (
        <p className="flex items-center gap-2 text-sm text-muted">
          <Wrench size={16} className="shrink-0" aria-hidden />
          {tools.map((t) => TOOL_LABELS[t]).join(", ")}
        </p>
      )}
      <div className="prose-chat max-w-prose leading-relaxed break-words">
        <Markdown remarkPlugins={[remarkGfm]}>{message.content}</Markdown>
      </div>
      {!!message.sources?.length && (
        <details className="max-w-prose text-sm">
          <summary className="min-h-11 content-center font-medium text-accent">
            Show {message.sources.length} {message.sources.length === 1 ? "source" : "sources"}
          </summary>
          <ol className="space-y-4">
            {message.sources.map((s) => (
              <li key={s.n}>
                <p className="font-medium">
                  [{s.n}] {s.section}, page {s.page}
                </p>
                <p className="mt-1 whitespace-pre-line text-muted">{s.text}</p>
              </li>
            ))}
          </ol>
        </details>
      )}
    </div>
  );
}

export function Chat({
  kind,
  conversationId,
  suggestions,
  placeholder,
  onTurn,
}: {
  kind: "cv" | "mentor";
  /** Fixed for the lifetime of the component; change `key` to switch. */
  conversationId: string | null;
  suggestions: string[];
  placeholder: string;
  onTurn?: (conversationId: string) => void;
}) {
  const [messages, setMessages] = useState<ChatMessage[]>();
  const [draft, setDraft] = useState<ChatMessage>();
  const [error, setError] = useState("");
  const [input, setInput] = useState("");
  const conversation = useRef(conversationId);
  const log = useRef<HTMLDivElement>(null);
  const loading = conversationId !== null && messages === undefined && !error;

  useEffect(() => {
    if (!conversationId) return;
    api<ChatMessage[]>(`/conversations/${conversationId}`).then(setMessages, (e: Error) =>
      setError(e.message),
    );
  }, [conversationId]);

  useEffect(() => {
    log.current?.scrollTo({ top: log.current.scrollHeight });
  }, [messages, draft]);

  const send = async (text: string) => {
    if (!text.trim() || draft) return;
    const before = messages ?? [];
    const reply: ChatMessage = { role: "assistant", content: "", tools: [] };
    setInput("");
    setError("");
    setMessages([...before, { role: "user", content: text }]);
    setDraft(reply);
    try {
      let finished = false;
      const body = { kind, message: text, conversation_id: conversation.current };
      for await (const event of streamChat(body)) {
        if (event.type === "conversation") conversation.current = event.data;
        else if (event.type === "token") reply.content += event.data;
        else if (event.type === "tool") reply.tools = [...reply.tools!, event.data];
        else if (event.type === "error") throw new Error(event.data);
        else {
          Object.assign(reply, event.data);
          finished = true;
        }
        setDraft({ ...reply });
      }
      if (!finished) throw new Error("The reply was cut off. Please try again.");
      setMessages([...before, { role: "user", content: text }, { ...reply }]);
      onTurn?.(conversation.current!);
    } catch (e) {
      // The server stores nothing for a failed turn, so hand the text back.
      setMessages(before);
      setInput(text);
      setError((e as Error).message);
    } finally {
      setDraft(undefined);
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void send(input);
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) submit(event);
  };

  return (
    <div className="flex h-[70dvh] min-h-96 flex-col rounded-lg border border-line bg-surface">
      <div ref={log} role="log" aria-label="Conversation" className="flex-1 space-y-6 overflow-y-auto p-4 sm:p-6">
        {loading && <Loading label="Loading conversation" />}
        {!loading && !messages?.length && (
          <div className="space-y-3">
            <p className="text-muted">Try asking</p>
            <ul className="space-y-2">
              {suggestions.map((s) => (
                <li key={s}>
                  <button
                    type="button"
                    onClick={() => void send(s)}
                    className="min-h-11 text-left text-accent underline decoration-line underline-offset-4 hover:decoration-accent"
                  >
                    {s}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {messages?.map((m, i) =>
          m.role === "user" ? (
            <p
              key={i}
              className="ml-auto w-fit max-w-[85%] rounded-lg bg-accent-soft px-4 py-3 break-words whitespace-pre-wrap"
            >
              {m.content}
            </p>
          ) : (
            <Reply key={i} message={m} />
          ),
        )}
        {draft && (draft.content || draft.tools?.length ? <Reply message={draft} /> : <Loading label="Thinking" />)}
      </div>
      <div className="space-y-3 border-t border-line p-3">
        <ErrorNote>{error}</ErrorNote>
        <form onSubmit={submit} className="flex items-end gap-2">
          <textarea
            aria-label="Message"
            rows={1}
            maxLength={4000}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder={placeholder}
            className="field-sizing-content max-h-40 min-h-11 flex-1 resize-none rounded-md border border-control bg-surface px-3 py-2 text-base placeholder:text-muted"
          />
          <button
            aria-label="Send"
            disabled={!input.trim() || !!draft || loading}
            className="inline-flex size-11 shrink-0 items-center justify-center rounded-md bg-accent text-on-accent transition-colors hover:bg-accent-hover disabled:opacity-60"
          >
            <ArrowUp size={20} aria-hidden />
          </button>
        </form>
      </div>
    </div>
  );
}
