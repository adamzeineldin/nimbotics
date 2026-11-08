// Why the Lab cannot reach the engine on this computer, and what to tell the visitor (DECISIONS.md D105, D110).
// No imports, so `node --test` can load it without the Next toolchain. lib/backend.tsx gathers the facts.

/** The oldest engine API this site works with. The engine reports its own in /api/health (`engine.api`). */
export const MIN_ENGINE_API = 1;

export const ENGINE_REASONS = ["refused", "waiting", "denied", "blocked", "wrong-service", "too-old", "no-answer"] as const;
export type EngineReason = (typeof ENGINE_REASONS)[number];

/** What a browser says about a website reaching this computer: "granted", "prompt", "denied", or null when unknown. */
export type AccessPermission = "granted" | "prompt" | "denied" | null;

export interface FailureFacts {
  /** The health check gave up waiting, rather than failing at once. */
  timedOut: boolean;
  /** A hint only: headless Chrome has reported "prompt" while denying. */
  permission: AccessPermission;
  safari: boolean;
  /** This page is https: Safari then blocks any http address as mixed content. */
  siteSecure: boolean;
  /** This page is itself on this computer, where browsers ask no permission to reach it. */
  siteLocal: boolean;
  /** Something answered a request the page could not read (no CORS for this site). */
  answered: boolean;
}

/** An engine this site can use, or why the health answer rules it out. */
export type EngineAnswer = { health: Record<string, unknown> } | { reason: "wrong-service" | "too-old" };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Read a 200 answer from the engine's port. Anything that is not a simulating engine is the wrong service. */
export function readEngineAnswer(body: unknown): EngineAnswer {
  if (!isRecord(body) || body.mode !== "engine") return { reason: "wrong-service" };
  const capabilities = isRecord(body.capabilities) ? body.capabilities : {};
  if (capabilities.simulate !== true) return { reason: "wrong-service" };
  const api = isRecord(body.engine) ? body.engine.api : undefined;
  return typeof api === "number" && api >= MIN_ENGINE_API ? { health: body } : { reason: "too-old" };
}

/** Why a health check that never got a readable answer failed. */
export function explainFailure(facts: FailureFacts): EngineReason {
  if (facts.safari && facts.siteSecure) return "blocked";
  // Browsers ask before a website reaches this computer, never when the page is on this computer already.
  const permission = facts.siteLocal ? null : facts.permission;
  if (permission === "denied") return "denied";
  if (facts.timedOut) return facts.siteLocal || permission === "granted" ? "no-answer" : "waiting";
  return facts.answered ? "wrong-service" : "refused";
}

const NOT_SAFARI = /Chrome|Chromium|CriOS|FxiOS|EdgiOS|Edg\/|OPR\/|OPiOS|Firefox|Android|iPhone|iPad|iPod/;

/** Desktop Safari: WebKit's own browser on a Mac. Chrome, Edge, Opera and every phone browser also say "Safari". */
export function isSafariUserAgent(userAgent: string): boolean {
  return /Version\/[\d.]+.*Safari\//.test(userAgent) && !NOT_SAFARI.test(userAgent);
}

function portOf(base: string): string {
  try {
    const url = new URL(base);
    return url.port || (url.protocol === "https:" ? "443" : "80");
  } catch {
    return base;
  }
}

export interface ReasonMessage {
  title: string;
  text: string;
  /** Which command to show with it: how to start the engine, how to update it, or none. */
  command: "start" | "update" | null;
  /** False when checking again cannot help by itself (Safari never reaches the engine), so the Lab says no "Looking…". */
  keepsLooking: boolean;
}

/** One message per reason, in words for someone who has never used a terminal before. */
export function reasonMessage(reason: EngineReason, base: string): ReasonMessage {
  const port = portOf(base);
  switch (reason) {
    case "refused":
      return {
        title: "Start the Nimbotics engine",
        text: "The Lab simulates every motion in MuJoCo before it trusts it. That work runs in the engine on your own " +
          "computer, and your runs stay there. Nothing is answering yet. If the engine is running in its terminal, " +
          "your browser or one of its extensions may be blocking this site from reaching it: try Chrome or Firefox " +
          "without extensions.",
        command: "start",
        keepsLooking: true,
      };
    case "waiting":
      return {
        title: "Allow this site to reach the engine",
        text: "The engine is running. Click Allow in your browser's prompt at the top of this window. The Lab carries " +
          "on by itself once you do.",
        command: null,
        keepsLooking: true,
      };
    case "denied":
      return {
        title: "Your browser is blocking the engine",
        text: "This site was refused permission to reach apps on your computer. Click the icon at the left of the " +
          "address bar, open the site's settings, allow access to apps and services on this device or your local " +
          "network, then reload this page.",
        command: null,
        keepsLooking: true,
      };
    case "blocked":
      return {
        title: "Safari cannot reach the engine",
        text: "Safari did not let this site reach the engine on your computer. Open this page in Chrome or " +
          "Firefox. Your engine does not need to change.",
        command: null,
        keepsLooking: false,
      };
    case "wrong-service":
      return {
        title: "Something else is using the engine's port",
        text: `A program on this computer answers on port ${port}, but it is not a Nimbotics engine this site can ` +
          "use. Close that program, then start the engine again.",
        command: "start",
        keepsLooking: true,
      };
    case "too-old":
      return {
        title: "Update your engine",
        text: "Your engine is older than this site. Stop it with Ctrl+C in its terminal, then run the install line " +
          "again: it updates the engine, keeps your runs and robots, and starts it.",
        command: "update",
        keepsLooking: true,
      };
    case "no-answer":
      return {
        title: "The engine is not answering",
        text: `Something on port ${port} took too long to answer. If the engine is still starting, wait for its ` +
          "ready line in the terminal. Otherwise stop it with Ctrl+C and start it again.",
        command: "start",
        keepsLooking: true,
      };
  }
}
