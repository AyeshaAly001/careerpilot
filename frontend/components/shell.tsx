"use client";

import {
  BriefcaseBusiness,
  ChartNoAxesColumn,
  Compass,
  FileText,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  MessagesSquare,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useEffect, useState } from "react";
import { api, getToken, signOut } from "@/lib/api";

const links = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/cv", label: "My CV", icon: FileText },
  { href: "/jobs", label: "Job match", icon: BriefcaseBusiness },
  { href: "/interviews", label: "Interviews", icon: MessagesSquare },
  { href: "/mentor", label: "Career mentor", icon: Compass },
  { href: "/roadmap", label: "Roadmap", icon: ListChecks },
  { href: "/evaluation", label: "Evaluation", icon: ChartNoAxesColumn },
];

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [user, setUser] = useState<{ email: string | null; is_guest: boolean }>();

  useEffect(() => {
    void getToken().then((token) => {
      if (!token) return router.replace("/");
      // Errors surface on the page itself; an expired session redirects.
      api<{ email: string | null; is_guest: boolean }>("/me").then(setUser, () => {});
    });
  }, [router]);

  return (
    <div className="lg:grid lg:min-h-dvh lg:grid-cols-[15rem_minmax(0,1fr)]">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:z-20 focus:bg-surface focus:p-3"
      >
        Skip to content
      </a>
      <div className="border-b border-line bg-surface lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col lg:border-r lg:border-b-0">
        <div className="flex h-16 items-center justify-between px-4 lg:px-6">
          <Link href="/dashboard" className="inline-flex min-h-11 items-center text-lg font-semibold tracking-tight"
          >
            CareerPilot
          </Link>
          <button
            type="button"
            aria-expanded={open}
            aria-controls="nav"
            aria-label={open ? "Close menu" : "Open menu"}
            onClick={() => setOpen(!open)}
            className="inline-flex size-11 items-center justify-center rounded-md hover:bg-accent-soft lg:hidden"
          >
            {open ? <X size={20} aria-hidden /> : <Menu size={20} aria-hidden />}
          </button>
        </div>
        <div id="nav" className={`${open ? "flex" : "hidden"} flex-1 flex-col p-3 lg:flex`}>
          <nav aria-label="Main" className="flex-1 space-y-1">
            {links.map(({ href, label, icon: Icon }) => {
              const active = pathname === href;
              return (
                <Link
                  key={href}
                  href={href}
                  aria-current={active ? "page" : undefined}
                  onClick={() => setOpen(false)}
                  className={`flex min-h-11 items-center gap-3 rounded-md px-3 text-sm transition-colors ${
                    active
                      ? "bg-accent-soft font-medium text-accent"
                      : "text-muted hover:bg-canvas hover:text-ink"
                  }`}
                >
                  <Icon size={16} aria-hidden />
                  {label}
                </Link>
              );
            })}
          </nav>
          <div className="mt-4 space-y-1">
            {user && (
              <p className={`px-3 text-sm text-muted ${user.is_guest ? "" : "truncate"}`}>
                {user.is_guest ? "Demo session, deleted after 24 hours" : user.email}
              </p>
            )}
            <button
              type="button"
              onClick={() => void signOut()}
              className="flex min-h-11 w-full items-center gap-3 rounded-md px-3 text-sm text-muted transition-colors hover:bg-canvas hover:text-ink"
            >
              <LogOut size={16} aria-hidden />
              {user?.is_guest ? "Leave demo" : "Sign out"}
            </button>
          </div>
        </div>
      </div>
      <main id="main" className="mx-auto w-full max-w-6xl px-4 py-8 lg:px-8">
        {children}
      </main>
    </div>
  );
}
