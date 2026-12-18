import Link from "next/link";

const TITLE = "The Lab is in the Nimbotics app";
const WHAT = "Robots learn and run in the Nimbotics app on your own computer, not on this website. The app simulates " +
  "every motion in MuJoCo and keeps your runs on your computer.";
const WHEN = "The Mac app (Apple silicon) is being finished and is not available to download yet.";

/** On the public website, where the Lab used to be (DECISIONS.md D125). Nothing to install is named until it exists. */
export function LabInApp() {
  return (
    <section aria-label={TITLE} className="soft-card mx-auto max-w-xl space-y-5 p-8 text-center">
      <p className="eyebrow">Runs happen on your computer</p>
      <h1 className="text-[28px] font-light tracking-[-0.02em]">{TITLE}</h1>
      <p className="text-sm text-ink-2">{WHAT}</p>
      <p className="text-sm text-ink-3">{WHEN}</p>
      <div className="mx-auto flex max-w-sm flex-col gap-2">
        <Link href="/library" className="button-primary">Browse the Library</Link>
      </div>
      <p className="text-xs text-ink-3">Every robot, skill and run shared so far is in the Library, free to look through.</p>
    </section>
  );
}

/** The same, in a small space: work asked for inside another page, such as adding a robot in the Library. */
export function LabInAppNote() {
  return (
    <div role="status" className="soft-card space-y-2 p-5 text-sm">
      <p className="font-medium">This runs in the Nimbotics app</p>
      <p className="text-ink-2">{WHAT} {WHEN}</p>
    </div>
  );
}
