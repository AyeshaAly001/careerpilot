import type { Metadata } from "next";
import { CVPage } from "@/features/cv/cv-page";

export const metadata: Metadata = { title: "My CV" };

export default function Page() {
  return <CVPage />;
}
