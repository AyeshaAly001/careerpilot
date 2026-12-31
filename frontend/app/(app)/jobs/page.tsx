import type { Metadata } from "next";
import { JobsPage } from "@/features/job-matching/jobs-page";

export const metadata: Metadata = { title: "Job match" };

export default function Page() {
  return <JobsPage />;
}
