"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";
import { startDemo, supabase, useAction } from "@/lib/api";
import { Button, ErrorNote, Field, inputClass } from "./ui";

export function SignIn() {
  const router = useRouter();
  const demo = useAction();
  const account = useAction();
  const [isNew, setIsNew] = useState(false);
  const [notice, setNotice] = useState("");

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const credentials = {
      email: String(form.get("email")),
      password: String(form.get("password")),
    };
    void account.run(async () => {
      const auth = supabase!.auth;
      const { data, error } = isNew
        ? await auth.signUp(credentials)
        : await auth.signInWithPassword(credentials);
      if (error) throw error;
      if (data.session) router.push("/dashboard");
      else setNotice("Check your email to confirm your account, then sign in.");
    });
  };

  return (
    <section
      aria-labelledby="start"
      className="space-y-6 self-center rounded-lg border border-line bg-surface p-6"
    >
      <div className="space-y-2">
        <h2 id="start" className="text-xl font-semibold tracking-tight">
          Try the demo
        </h2>
        <p className="text-sm text-muted">
          Starts with a fictional sample CV. You can upload your own, and everything is deleted
          after 24 hours.
        </p>
      </div>
      <Button
        className="w-full"
        pending={demo.pending}
        onClick={() =>
          void demo.run(async () => {
            await startDemo();
            router.push("/dashboard");
          })
        }
      >
        Start demo
      </Button>
      <ErrorNote>{demo.error}</ErrorNote>
      {supabase && (
        <form onSubmit={submit} className="space-y-4 border-t border-line pt-6">
          <h2 className="font-semibold">{isNew ? "Create an account" : "Sign in"}</h2>
          <Field label="Email">
            <input name="email" type="email" required autoComplete="email" className={inputClass} />
          </Field>
          <Field label="Password">
            <input
              name="password"
              type="password"
              required
              minLength={8}
              autoComplete={isNew ? "new-password" : "current-password"}
              className={inputClass}
            />
          </Field>
          <Button variant="secondary" className="w-full" pending={account.pending}>
            {isNew ? "Create account" : "Sign in"}
          </Button>
          <ErrorNote>{account.error}</ErrorNote>
          {notice && (
            <p role="status" className="text-sm">
              {notice}
            </p>
          )}
          <button
            type="button"
            onClick={() => setIsNew(!isNew)}
            className="min-h-11 text-sm text-accent underline"
          >
            {isNew ? "I already have an account" : "Create an account"}
          </button>
        </form>
      )}
    </section>
  );
}
