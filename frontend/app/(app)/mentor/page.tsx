import type { Metadata } from "next";
import { MentorPage } from "@/features/career-chat/mentor-page";

export const metadata: Metadata = { title: "Career mentor" };

export default function Page() {
  return <MentorPage />;
}
