import Link from "next/link";
import { AppTabs } from "./home/AppTabs";
import { EffectGraph } from "./home/EffectGraph";
import { RobotMorph } from "./home/RobotMorph";

const PILL = "inline-flex min-h-11 items-center rounded-full px-[22px] text-[15px] font-medium transition-colors";
const PILL_SOLID = `${PILL} bg-ink text-bg hover:bg-white`;
const PILL_OUTLINE = `${PILL} border border-line-strong hover:border-ink`;
const SECTION = "mx-auto w-full max-w-[1280px]";
const SECTION_TITLE = "text-[30px] leading-[1.12] font-medium tracking-[-0.025em] md:text-[38px]";

/** The home page (D126): the pitch, what the app does with a task, and what saving skills changes. */
export function Overview() {
  return (
    <div className="space-y-28 pb-10">
      <section data-home-hero className={`${SECTION} flex flex-col items-center gap-[22px] pt-10 text-center`}>
        <h1 className="text-[38px] leading-[1.08] font-medium tracking-[-0.03em] text-balance md:text-[56px]">
          One robot learns it. <span className="text-accent">Every robot keeps it.</span>
        </h1>
        <p className="max-w-[560px] text-[17px] text-ink-2">
          Pick a robot and describe a task. Nimbotics learns it in simulation on your Mac and saves what passes for the next robot.
        </p>
        <div className="flex flex-wrap justify-center gap-2.5 pt-2">
          <Link href="/engine" className={PILL_SOLID}>Get the app</Link>
          <a href="#in-the-app" className={PILL_OUTLINE}>See it in the app</a>
        </div>
        <RobotMorph />
        <p className="text-[13px] text-ink-3">The same skill, re-solved for each robot’s own body.</p>
      </section>

      <section id="in-the-app" aria-labelledby="in-the-app-h" className={`${SECTION} scroll-mt-28 space-y-12`}>
        <div className="space-y-3.5">
          <p className="text-[13px] text-accent">In the app</p>
          <h2 id="in-the-app-h" className={`${SECTION_TITLE} max-w-[720px]`}>Describe a task. The app works out what it takes.</h2>
        </div>
        <AppTabs />
      </section>

      <section aria-labelledby="effect-h" className={`${SECTION} space-y-10`}>
        <div className="space-y-4">
          <h2 id="effect-h" className={`${SECTION_TITLE} max-w-[720px]`}>Each robot starts further ahead</h2>
          <p className="max-w-[620px] text-[17px] text-ink-2">
            The first robot to meet a task learns it from scratch. Every robot after that starts from the saved skill and only
            has to work out its own motion.
          </p>
        </div>
        <EffectGraph />
      </section>

      <section className={SECTION}>
        <div className="home-dots flex flex-col items-center gap-[22px] rounded-xl border border-line bg-panel px-6 py-[72px] text-center">
          <h2 className={SECTION_TITLE}>Open the app. Pick a robot.</h2>
          <p className="max-w-[460px] text-base text-ink-2">The app and its simulator are free. The shared Library is part of Nimbotics Cloud.</p>
          <Link href="/engine" className={PILL_SOLID}>Get the app</Link>
        </div>
      </section>
    </div>
  );
}
