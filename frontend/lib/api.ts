"use client";

import { createClient } from "@supabase/supabase-js";
import { useCallback, useEffect, useState } from "react";
import type { ChatMessage } from "./types";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const GUEST_KEY = "careerpilot.guest";

const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
/** Null when accounts are not configured; the guest demo still works. */
export const supabase = url && key ? createClient(url, key) : null;

export async function getToken(): Promise<string | null> {
  const session = (await supabase?.auth.getSession())?.data.session;
  return session?.access_token ?? localStorage.getItem(GUEST_KEY);
}

export async function startDemo() {
  const { token } = await api<{ token: string }>("/auth/demo", { method: "POST" });
  localStorage.setItem(GUEST_KEY, token);
}

export async function signOut() {
  localStorage.removeItem(GUEST_KEY);
  await supabase?.auth.signOut();
  // A full reload drops every trace of the previous user from memory.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign("/");
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const token = await getToken();
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch(`${API}/api${path}`, { ...init, headers });
  } catch {
    throw new Error("CareerPilot can't be reached. Check your connection and try again.");
  }
  if (response.ok) return response;
  if (response.status === 401) await signOut();
  const detail = (await response.json().catch(() => null))?.detail;
  throw new Error(
    typeof detail === "string" ? detail : "That didn't work. Check what you entered and try again.",
  );
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await request(path, init);
  return response.status === 204 ? (undefined as T) : response.json();
}

export const post = <T,>(path: string, body?: unknown) =>
  api<T>(path, { method: "POST", body: JSON.stringify(body ?? {}) });

export const remove = (path: string) => api<void>(path, { method: "DELETE" });

type ChatEvent =
  | { type: "conversation" | "token" | "tool" | "error"; data: string }
  | { type: "final"; data: Omit<ChatMessage, "role"> };

export async function* streamChat(body: {
  kind: "cv" | "mentor";
  message: string;
  conversation_id: string | null;
}): AsyncGenerator<ChatEvent> {
  const response = await request("/chat", { method: "POST", body: JSON.stringify(body) });
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += value;
    const parts = buffer.split("\n\n");
    buffer = parts.pop()!;
    for (const part of parts) {
      if (part.startsWith("data: ")) yield JSON.parse(part.slice(6));
    }
  }
}

/** Load a resource, with manual reload and local replacement after a mutation. */
export function useResource<T>(path: string) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();

  const reload = useCallback(
    () =>
      api<T>(path).then(
        (value) => {
          setData(value);
          setError(undefined);
        },
        (e: Error) => setError(e.message),
      ),
    [path],
  );

  useEffect(() => {
    void reload();
  }, [reload]);

  return { data, setData, error, reload };
}

/** Run an action while tracking its pending and error state. */
export function useAction() {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string>();

  const run = useCallback(async (action: () => Promise<unknown>) => {
    setPending(true);
    setError(undefined);
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setPending(false);
    }
  }, []);

  return { pending, error, run };
}
