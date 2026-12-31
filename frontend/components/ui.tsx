import { CircleAlert, CircleCheck, CircleDashed, CircleX, LoaderCircle, Trash2 } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import type { MatchStatus } from "@/lib/types";

const variants = {
  primary: "bg-accent text-on-accent hover:bg-accent-hover",
  secondary: "border border-control bg-surface hover:bg-accent-soft",
};

export function buttonClass(variant: keyof typeof variants = "primary") {
  return `inline-flex min-h-11 items-center justify-center gap-2 rounded-md px-4 text-sm font-medium transition-colors disabled:opacity-60 ${variants[variant]}`;
}

export function Button({
  variant = "primary",
  pending = false,
  children,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: keyof typeof variants;
  pending?: boolean;
}) {
  return (
    <button
      {...props}
      disabled={pending || props.disabled}
      className={`${buttonClass(variant)} ${className}`}
    >
      {pending && <LoaderCircle size={16} className="animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function DeleteButton({ label, onDelete }: { label: string; onDelete: () => void }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={() => window.confirm(`${label}? This can't be undone.`) && onDelete()}
      className="inline-flex size-11 shrink-0 items-center justify-center rounded-md text-muted transition-colors hover:bg-danger-soft hover:text-danger"
    >
      <Trash2 size={16} aria-hidden />
    </button>
  );
}

export const inputClass =
  "block w-full rounded-md border border-control bg-surface px-3 py-2 text-base placeholder:text-muted sm:text-sm min-h-11";

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="block space-y-2">
      <span className="block text-sm font-medium">{label}</span>
      {children}
      {hint && <span className="block text-sm text-muted">{hint}</span>}
    </label>
  );
}

export function PageHeader({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <header className="mb-8 flex flex-wrap items-start justify-between gap-4">
      <div className="space-y-2">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="max-w-prose text-muted">{description}</p>}
      </div>
      {action}
    </header>
  );
}

export function ErrorNote({ children, onRetry }: { children?: ReactNode; onRetry?: () => void }) {
  if (!children) return null;
  return (
    <div
      role="alert"
      className="flex items-start gap-2 rounded-md bg-danger-soft px-4 py-3 text-sm text-danger"
    >
      <CircleAlert size={16} className="mt-0.5 shrink-0" aria-hidden />
      <span>{children}</span>
      {onRetry && (
        <button type="button" onClick={onRetry} className="ml-auto font-medium underline">
          Try again
        </button>
      )}
    </div>
  );
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <p role="status" className="flex items-center gap-2 py-8 text-sm text-muted">
      <LoaderCircle size={16} className="animate-spin" aria-hidden />
      {label}
    </p>
  );
}

export function Empty({
  title,
  children,
  action,
}: {
  title: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="space-y-4 py-8">
      <div className="space-y-2">
        <h2 className="text-lg font-semibold">{title}</h2>
        <p className="max-w-prose text-muted">{children}</p>
      </div>
      {action}
    </div>
  );
}

const statuses = {
  matched: { label: "Matched", icon: CircleCheck, className: "text-accent" },
  partial: { label: "Partial", icon: CircleDashed, className: "text-warn" },
  missing: { label: "Missing", icon: CircleX, className: "text-danger" },
};

export function StatusLabel({ status }: { status: MatchStatus }) {
  const { label, icon: Icon, className } = statuses[status];
  return (
    <span className={`inline-flex h-6 items-center gap-2 text-sm font-medium ${className}`}>
      <Icon size={16} aria-hidden />
      {label}
    </span>
  );
}

export function Meter({ value, label }: { value: number; label: string }) {
  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={100}
      className="h-2 overflow-hidden rounded-sm bg-line"
    >
      <div className="h-full bg-accent transition-[width]" style={{ width: `${value}%` }} />
    </div>
  );
}
