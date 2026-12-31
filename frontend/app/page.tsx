import { SignIn } from "@/components/sign-in";

const features = [
  ["Know what your CV says", "Ask questions and see the exact lines each answer came from."],
  ["See where you stand", "Compare your CV with a job and get evidence for every match."],
  ["Practise the interview", "Rehearse interviews built from your own experience, scored by rubric."],
  ["Close the gaps", "Turn missing skills into a weekly plan you can tick off."],
];

export default function Home() {
  return (
    <main className="mx-auto grid min-h-dvh max-w-6xl content-center gap-12 px-4 py-12 lg:grid-cols-[minmax(0,1fr)_24rem] lg:gap-16 lg:px-8">
      <div className="space-y-12">
        <div className="space-y-4">
          <p className="text-lg font-semibold tracking-tight text-accent">CareerPilot</p>
          <h1 className="max-w-xl text-4xl font-semibold tracking-tight sm:text-5xl">
            Career advice that has read your CV
          </h1>
          <p className="max-w-prose text-lg text-muted">
            Upload a CV, check it against real jobs, practise the interview and plan what to learn
            next.
          </p>
        </div>
        <dl className="grid gap-x-8 gap-y-6 sm:grid-cols-2">
          {features.map(([title, text]) => (
            <div key={title} className="space-y-1">
              <dt className="font-medium">{title}</dt>
              <dd className="text-muted">{text}</dd>
            </div>
          ))}
        </dl>
      </div>
      <SignIn />
    </main>
  );
}
