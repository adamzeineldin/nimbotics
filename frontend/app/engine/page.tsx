import Link from "next/link";
import type { ReactNode } from "react";
import { ConnectedComputers } from "@/components/ConnectedComputers";
import { EngineSteps } from "@/components/lab/EngineNeeded";

export const metadata = { title: "The engine · Nimbotics" };

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h2 className="text-lg font-medium">{title}</h2>
      <div className="space-y-2 text-[15px] leading-relaxed text-ink-2">{children}</div>
    </section>
  );
}

/** What the local engine is and how to start it (DECISIONS.md D104, D105). Every claim matches app/engine_cli.py. */
export default function Page() {
  return (
    <article className="mx-auto max-w-2xl space-y-8">
      <header className="space-y-2">
        <p className="eyebrow">Nimbotics engine</p>
        <h1 className="text-[34px] font-light tracking-[-0.025em]">Run the Lab on your computer</h1>
        <p className="text-[15px] leading-relaxed text-ink-2">
          The Library lives on this site: every robot, skill and run anyone has shared. The Lab&apos;s work, simulating
          each motion in MuJoCo before it is trusted, runs in the engine on your own computer. Start it, open
          the <Link href="/lab" className="text-accent hover:underline">Lab</Link>, and the Lab finds it by itself.
        </p>
      </header>
      <Section title="Start it">
        <EngineSteps />
      </Section>
      <Section title="What it does and does not do">
        <ul className="list-disc space-y-1 pl-5">
          <li>It listens only on your own computer (127.0.0.1, port 7860). Other machines cannot reach it.</li>
          <li>Robots you add or upload while it runs go to the engine, not to the Library.</li>
          <li>It keeps its runs, videos and robots in a <span className="font-mono text-sm">.nimbotics</span> folder
            in your home folder, and never writes to this site&apos;s database.</li>
          <li>It needs no account. Pages from this site may call it; other websites may not.</li>
          <li>Planning uses the offline planner unless you give the engine your own model key
            (<span className="font-mono text-sm">MODEL_API_KEY</span>).</li>
          <li>Opening the Lab copies public skills from the Library. It does not copy other people&apos;s uploaded robots.</li>
          <li>Nothing leaves your computer until you press Share to the Library, and then it stays private until you make it public.</li>
          <li>Once public, a shared skill is re-run by Nimbotics. Until then it says it was simulation-verified on your computer. If the re-run does not match what it claims, it leaves the public Library and you are told why.</li>
        </ul>
      </Section>
      <Section title="Connected computers">
        <ConnectedComputers />
      </Section>
      <Section title="If the Lab cannot find it">
        <p>
          Check that the engine is still running in its terminal. Your browser may ask whether this site may reach
          devices on your local network: allow it, because that is how the page talks to the engine.
        </p>
      </Section>
    </article>
  );
}
