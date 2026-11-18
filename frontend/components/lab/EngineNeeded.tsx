"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";
import { ENGINE_BASE } from "@/lib/api";
import { browserStorage } from "@/lib/backend";
import {
  CURL_INSTALL, ENGINE_GUIDE, INSTALL_COMMAND, READ_FIRST_COMMANDS, START_COMMAND, engineSeen,
  visitorPlatform, type VisitorPlatform,
} from "@/lib/engineInstall";
import { isSafariUserAgent, reasonMessage, type EngineReason, type ReasonMessage } from "@/lib/engineReach";
import { Disclosure } from "../ui";

const noSubscribe = () => () => {};

interface UserAgentData { platform?: string }

function readPlatform(): VisitorPlatform {
  const hinted = (navigator as Navigator & { userAgentData?: UserAgentData }).userAgentData?.platform;
  return visitorPlatform(hinted || navigator.platform || "", navigator.userAgent, navigator.maxTouchPoints ?? 0);
}

/** The visitor's kind of computer, read after hydration: the page is a static export, so the server cannot know. */
export function useVisitorPlatform(): VisitorPlatform {
  return useSyncExternalStore(noSubscribe, readPlatform, () => "unknown");
}

/** Desktop Safari on this https site, which blocks the engine's http address. */
export function useSafariBlocks(): boolean {
  return useSyncExternalStore(
    noSubscribe, () => window.location.protocol === "https:" && isSafariUserAgent(navigator.userAgent), () => false,
  );
}

/** True once this browser has reached an engine (remembered in localStorage, lib/engineInstall.ts). */
function useEngineSeen(): boolean {
  return useSyncExternalStore(noSubscribe, () => engineSeen(browserStorage()), () => false);
}

export function Command({ command, label }: { command: string; label?: string }) {
  return (
    <pre aria-label={label} className="overflow-x-auto rounded-md bg-panel-2 px-3 py-2 font-mono text-xs text-ink">{command}</pre>
  );
}

function PlatformNote({ platform }: { platform: VisitorPlatform }) {
  if (platform === "windows") {
    return (
      <p role="note" className="text-sm text-warn">
        The engine does not run on Windows yet, because it has not been tested there. It runs on Apple Silicon Macs
        and on 64-bit Linux.
      </p>
    );
  }
  if (platform === "phone") {
    return (
      <p role="note" className="text-sm text-warn">
        The engine runs on a computer, not a phone or tablet. Open this page on a Mac or Linux computer.
      </p>
    );
  }
  return null;
}

/**
 * Until the installer is published (lib/engineInstall.ts) there is nothing to download: a Mac app is being built and
 * tested first (DECISIONS.md D122). No source steps here, on purpose: the site does not send visitors to clone the repo.
 */
export function EngineComingSoon() {
  return (
    <div role="note" aria-label="The engine download is coming soon" className="space-y-2 rounded-md bg-panel-2 p-4 text-left">
      <p className="text-sm font-medium text-ink">The engine download is coming soon</p>
      <p className="text-sm text-ink-2">
        We are finishing a Mac app (Apple silicon) that runs the Lab&apos;s simulations on your computer: open it and
        the Lab finds it by itself, no terminal needed. It is not available to download yet. Until then you can browse
        every robot, skill and run in the <Link href="/library" className="text-accent hover:underline">Library</Link>.
      </p>
    </div>
  );
}

/** Install for Mac and Linux: one line, the read-first alternative and the note for Linux without curl. */
export function InstallSteps() {
  const platform = useVisitorPlatform();
  if (!ENGINE_GUIDE.installer) return <EngineComingSoon />;
  return (
    <div className="space-y-3 text-left">
      <PlatformNote platform={platform} />
      <ol className="space-y-3">
        <li className="space-y-1">
          <p className="text-sm text-ink-2">1. Open Terminal (on a Mac: press ⌘ Space, type Terminal, press Return).</p>
        </li>
        <li className="space-y-1">
          <p className="text-sm text-ink-2">2. Paste this line and press Return. It installs the engine, then starts it.</p>
          <Command command={INSTALL_COMMAND} label="Install command" />
        </li>
        <li className="space-y-1">
          <p className="text-sm text-ink-2">
            3. Leave that window open while you use the Lab: the engine stops when you close it or restart the
            computer. Next time, start it again with:
          </p>
          <Command command={START_COMMAND} label="Start command" />
        </li>
      </ol>
      <p className="text-xs text-ink-3">
        Linux says <span className="font-mono">curl: command not found</span>? Install it first
        with <span className="font-mono">{CURL_INSTALL.debian}</span> (Debian, Ubuntu)
        or <span className="font-mono">{CURL_INSTALL.fedora}</span> (Fedora).
      </p>
      <Disclosure summary="Read the installer before it runs">
        <div className="space-y-2 text-sm text-ink-2">
          <p>Save it, read it, then run it. macOS may warn when you paste a command into Terminal: check that it is the one on this page.</p>
          {READ_FIRST_COMMANDS.map((c) => <Command key={c} command={c} />)}
        </div>
      </Disclosure>
    </div>
  );
}

/** On /engine: installing works from Safari, but the Lab will not reach the engine from it. */
export function SafariNotice() {
  if (!useSafariBlocks()) return null;
  return (
    <p role="note" className="soft-card p-4 text-sm text-warn">
      {reasonMessage("blocked", ENGINE_BASE).text}{ENGINE_GUIDE.installer && " You can still install it from here."}
    </p>
  );
}

/** The steps for a reason that has a command: start (a returning visitor sees one line first) or update. */
function ReasonCommand({ command }: { command: "start" | "update" }) {
  const seen = useEngineSeen();
  if (!ENGINE_GUIDE.installer) return <EngineComingSoon />;
  if (command === "update") {
    return <Command command={ENGINE_GUIDE.update} label="Install command" />;
  }
  if (!seen) return <InstallSteps />;
  return (
    <div className="space-y-3 text-left">
      <p className="text-sm text-ink-2">Open a terminal and run this, then leave that window open while you use the Lab:</p>
      <Command command={ENGINE_GUIDE.start} label="Start command" />
      <Disclosure summary="Not installed on this computer?">
        <InstallSteps />
      </Disclosure>
    </div>
  );
}

/**
 * With nothing to download yet (EngineComingSoon), no message may point at an install line or a terminal: these say
 * what is wrong without them. The Lab keeps looking, so a Mac app being tested on this computer is still found.
 */
const COMING_SOON_WORDS: Partial<Record<EngineReason, { title: string; text: string }>> = {
  refused: {
    title: "The Lab runs on your computer",
    text: "The Lab simulates every motion in MuJoCo before it trusts it. That work runs in the Nimbotics engine on " +
      "your own computer, and your runs stay there.",
  },
  "too-old": {
    title: "This engine is older than this site",
    text: "The engine on this computer is too old for this site. Newer versions will come with the Mac app.",
  },
  "no-answer": {
    title: "The engine is not answering",
    text: "The engine on this computer took too long to answer. If it is still starting, give it a moment; " +
      "otherwise quit it and open it again.",
  },
  "wrong-service": {
    title: "Something else is using the engine's port",
    text: "A program on this computer answers where the engine should be, but it is not a Nimbotics engine this site " +
      "can use. Close that program.",
  },
};

function shownMessage(reason: EngineReason | null): ReasonMessage {
  const message = reasonMessage(reason ?? "refused", ENGINE_BASE);
  const words = ENGINE_GUIDE.installer ? undefined : COMING_SOON_WORDS[reason ?? "refused"];
  return words ? { ...message, ...words } : message;
}

interface EngineNeededProps {
  /** Why no engine can be used; null is read as nothing answering yet. */
  reason: EngineReason | null;
  onRecheck: () => void;
}

/** Shown in the Lab when this site does not simulate and no engine it can use answers on this computer. */
export function EngineNeeded({ reason, onRecheck }: EngineNeededProps) {
  const message = shownMessage(reason);
  return (
    <section aria-label="Start the Nimbotics engine" className="soft-card mx-auto max-w-xl space-y-5 p-8">
      <div className="space-y-2 text-center">
        <p className="eyebrow">Runs happen on your computer</p>
        <h1 className="text-[28px] font-light tracking-[-0.02em]">{message.title}</h1>
        <p className="text-sm text-ink-3">{message.text}</p>
      </div>
      {message.command && <ReasonCommand command={message.command} />}
      <div className="flex flex-col items-center gap-2">
        {message.keepsLooking && (
          <p className="animate-pulse text-xs text-ink-3">
            Looking for the engine at <span className="font-mono">{ENGINE_BASE}</span>…
          </p>
        )}
        <button type="button" onClick={onRecheck} className="button-secondary">Check again</button>
        <Link href="/engine" className="text-xs text-accent hover:underline">More about the engine →</Link>
      </div>
    </section>
  );
}

/** The same, in a small space: work asked for inside another page, such as adding a robot in the Library. */
export function EngineNeededNote({ reason, onRecheck }: EngineNeededProps) {
  const message = shownMessage(reason);
  return (
    <div role="status" className="soft-card space-y-2 p-5 text-sm">
      <p className="font-medium">{message.title}</p>
      <p className="text-ink-2">
        This runs in the Nimbotics engine on your computer at <span className="font-mono text-xs">{ENGINE_BASE}</span>.{" "}
        {message.text}
      </p>
      <p className="flex flex-wrap items-center gap-3 text-xs">
        <Link href="/engine" className="text-accent hover:underline">
          {ENGINE_GUIDE.installer ? "How to start the engine →" : "About the engine →"}
        </Link>
        <button type="button" onClick={onRecheck} className="text-ink-3 hover:underline">Check again</button>
      </p>
    </div>
  );
}

/** Next to the Lab's title while it runs on the engine. */
export function EngineBadge() {
  return (
    <span title={`Runs on the Nimbotics engine at ${ENGINE_BASE}`}
      className="inline-flex items-center gap-1.5 rounded-full border border-line px-2.5 py-0.5 font-mono text-[11px] text-good">
      <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-good" /> on your computer
    </span>
  );
}
