export type Profile = {
  name: string;
  headline: string;
  summary: string;
  skills: string[];
  experience: { title: string; company: string; period: string; highlights: string[] }[];
  education: { qualification: string; institution: string; period: string }[];
  projects: { name: string; description: string; technologies: string[] }[];
  weaknesses: { area: string; issue: string; suggestion: string }[];
  removed_claims: string[];
};

export type CV = {
  id: string;
  filename: string;
  status: "processing" | "ready" | "failed";
  error: string | null;
  profile: Profile | null;
};

export type MatchStatus = "matched" | "partial" | "missing";

export type Job = {
  id: string;
  title: string;
  company: string | null;
  score: number;
  created_at: string;
  report: {
    summary: string;
    requirements: {
      skill: string;
      importance: "required" | "preferred";
      status: MatchStatus;
      evidence: string;
      unverified: boolean;
    }[];
    cv_edits: { section: string; current: string; suggested: string; reason: string }[];
  };
};

export type Turn = {
  question: string;
  competency: string;
  follow_up: boolean;
  answer?: string;
  evaluation?: {
    relevance: number;
    depth: number;
    clarity: number;
    feedback: string;
    advice: string;
  };
};

export type Interview = {
  id: string;
  kind: "technical" | "hr";
  role: string;
  status: "active" | "completed";
  turns: Turn[];
  total: number;
  created_at: string;
  report: {
    overall: number;
    rubric: Record<string, number>;
    summary: string;
    strengths: string[];
    improvements: string[];
  } | null;
};

export type Roadmap = {
  id: string;
  goal: string;
  progress: number;
  weeks: {
    title: string;
    objective: string;
    tasks: { text: string; done: boolean }[];
    resources: { title: string; kind: string; url: string }[];
  }[];
};

export type Source = { n: number; section: string; page: number; text: string };

export type ChatMessage = {
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
  tools?: string[];
};

export type Evaluations = {
  retrieval: {
    cases: number;
    run_at: string;
    modes: Record<string, Record<string, number>>;
  } | null;
  answers: {
    provider: string;
    model: string;
    cases: number;
    errors: number;
    answer_accuracy: number | null;
    citation_accuracy: number | null;
    correct_refusals: number | null;
    p50_seconds: number | null;
    p95_seconds: number | null;
    run_at: string;
  }[];
};

export type Usage = {
  task: string;
  provider: string;
  model: string;
  calls: number;
  errors: number;
  avg_latency_ms: number;
  tokens: number;
};
