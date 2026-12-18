import type {
  BlogPost, BlogPostInput, DesignResult, EnginePairing, ExecuteOn, ExperienceCapsule, LearningCheck, PairingView,
  LinkStatus, NewToken, PullResult, ReasoningMode, RedirectLink, ShareResult,
  PublicUser, RobotSummary, RunEvent, RunRecord, ScoutPlan, SharedKind, UploadResult, Visibility, VisibilityPlan,
} from "./types";
import { isStripePage } from "./cloudPlan";
import { resolveUrl } from "./workspacePick";

// "localhost", not 127.0.0.1: the pages run on localhost:3000, and browsers only send the sign-in cookie
// (SameSite=Lax) to an API on the same site; localhost and 127.0.0.1 count as different sites.
export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000").replace(/\/$/, "");
/** The Nimbotics engine on the visitor's computer (`nimbotics-engine`), used when the site does not simulate (D105). */
export const ENGINE_BASE = (process.env.NEXT_PUBLIC_ENGINE_BASE ?? "http://localhost:17860").replace(/\/$/, "");

export class ApiError extends Error {
  /** `detail` is the response's raw detail when it is structured (e.g. a visibility plan to confirm). */
  constructor(public readonly status: number, message: string, public readonly detail?: unknown) {
    super(message);
  }
}

/** `base` is the site unless a caller works with the engine (lib/backend.tsx). */
export function apiUrl(path: string, base: string = API_BASE): string {
  return resolveUrl(path, base);
}

export async function apiFetch<T>(path: string, init?: RequestInit, base: string = API_BASE): Promise<T> {
  let res: Response;
  try {
    res = await fetch(apiUrl(path, base), {
      ...init,
      headers: { "content-type": "application/json", ...(init?.headers ?? {}) },
      cache: "no-store",
      credentials: "include",
    });
  } catch {
    throw new ApiError(0, `Backend unreachable at ${base}`);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = typeof body?.detail === "string" ? body.detail
      : Array.isArray(body?.detail) ? body.detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join("; ") || res.statusText
      : res.statusText;
    throw new ApiError(res.status, `${res.status}: ${detail}`, body?.detail);
  }
  if (res.status === 204) return null as T;
  return res.json() as Promise<T>;
}

/** Copy public skills from the Library to the engine at `base` (DECISIONS.md D107). */
export function pullLibrary(base: string): Promise<PullResult> {
  return apiFetch<PullResult>("/api/link/pull", { method: "POST" }, base);
}

/** The site makes a token for the signed-in visitor and the page hands it to their engine; nobody copies a secret.
 * If the engine does not take it, the token is revoked again so it cannot linger. */
export async function connectEngine(base: string): Promise<LinkStatus> {
  const made = await apiFetch<NewToken>("/api/tokens", {
    method: "POST", body: JSON.stringify({ name: `Computer connected ${new Date().toLocaleDateString()}` }),
  });
  try {
    return await apiFetch<LinkStatus>("/api/link/token", { method: "PUT", body: JSON.stringify({ token: made.token }) }, base);
  } catch (e) {
    await revokeToken(made.token_id).catch(() => null);
    throw e;
  }
}

/** In the app: the engine asks the Library for a pairing the person approves in their browser (D125). */
export function startPairing(base: string): Promise<EnginePairing> {
  return apiFetch<EnginePairing>("/api/link/pairing", { method: "POST" }, base);
}

/** The pairing still waiting on the engine, after the Lab was reloaded. */
export function waitingPairing(base: string): Promise<EnginePairing> {
  return apiFetch<EnginePairing>("/api/link/pairing", undefined, base);
}

/** Asks the engine whether the person has approved yet; `connected` turns true when they have. */
export function claimPairing(base: string): Promise<LinkStatus> {
  return apiFetch<LinkStatus>("/api/link/pairing/claim", { method: "POST" }, base);
}

/** On the Library's site: the pairing a signed-in person was sent to approve. */
export function getPairing(pairingId: string): Promise<PairingView> {
  return apiFetch<PairingView>(`/api/pairings/${encodeURIComponent(pairingId)}`);
}

export function approvePairing(pairingId: string): Promise<null> {
  return apiFetch<null>(`/api/pairings/${encodeURIComponent(pairingId)}/approve`, { method: "POST" });
}

/** The engine forgets its token. The token itself is revoked from the /engine page, which holds the visitor's sign-in. */
export function disconnectEngine(base: string): Promise<null> {
  return apiFetch<null>("/api/link/token", { method: "DELETE" }, base);
}

export function revokeToken(tokenId: string): Promise<null> {
  return apiFetch<null>(`/api/tokens/${encodeURIComponent(tokenId)}`, { method: "DELETE" });
}

export function shareSkill(skillId: string, base: string): Promise<ShareResult> {
  return apiFetch<ShareResult>("/api/link/share", { method: "POST", body: JSON.stringify({ skill_id: skillId }) }, base);
}

/** Add a catalog arm to the fleet (its passport is computed from the model first). */
export function enableRobot(robotId: string, base: string = API_BASE): Promise<RobotSummary> {
  return apiFetch<RobotSummary>(`/api/robots/${robotId}/enable`, { method: "POST" }, base);
}

export function startMotionCheck(robotId: string, seed = 7, base: string = API_BASE): Promise<RunRecord> {
  return apiFetch<RunRecord>(`/api/robots/${robotId}/motion-check`, {
    method: "POST",
    body: JSON.stringify({ seed }),
  }, base);
}

/** `publish`: save the verified skill with the run, so nothing waits on a separate save step. */
export function startDiscover(
  robotId: string, sceneSeed: number, taskFamily = "wall_reach_v1", publish = false, base: string = API_BASE,
): Promise<RunRecord> {
  return apiFetch<RunRecord>("/api/runs/discover", {
    method: "POST",
    body: JSON.stringify({ robot_id: robotId, scene_seed: sceneSeed, task_family: taskFamily, publish }),
  }, base);
}

/** Before anything learns: does the robot know the task, does another robot, or nobody? (rules, no model call) */
export async function checkLearning(
  robotId: string, taskFamily: string, fromRobotId: string | null, base: string = API_BASE,
): Promise<LearningCheck> {
  try {
    return await apiFetch<LearningCheck>("/api/library/check", {
      method: "POST",
      body: JSON.stringify({ robot_id: robotId, task_family: taskFamily, from_robot_id: fromRobotId }),
    }, base);
  } catch (e) {
    // FastAPI's bare "Not Found" means the route itself is missing: the backend predates the librarian check.
    if (e instanceof ApiError && e.message === "404: Not Found") throw new ApiError(404, OLD_BACKEND);
    throw e;
  }
}

const OLD_BACKEND = "The backend is older than this page and has no librarian check. Restart it to load the current code.";

/** Try another robot's skill on the layout of this robot's skill; the backend keeps it only if it is better. */
export function startImprove(skillId: string, sourceSkillId: string, base: string = API_BASE): Promise<RunRecord> {
  return apiFetch<RunRecord>(`/api/skills/${encodeURIComponent(skillId)}/improve`, {
    method: "POST", body: JSON.stringify({ source_skill_id: sourceSkillId }),
  }, base);
}

/** Upload your own arm: the file itself is the request body (.xml, .urdf or .zip). */
/** Upload a robot. Several possible arms: 409 with `ApiError.detail.options`; repeat with one as `tool`, or with
 * `modelOnly` to keep it without an arm. */
export function uploadRobot(
  file: File, name: string, opts: { tool?: string; modelOnly?: boolean } = {}, base: string = API_BASE,
): Promise<UploadResult> {
  const q = new URLSearchParams({
    name, filename: file.name, ...(opts.tool ? { tool: opts.tool } : {}), ...(opts.modelOnly ? { mode: "model_only" } : {}),
  });
  return apiFetch<UploadResult>(`/api/robots/upload?${q}`, {
    method: "POST", body: file, headers: { "content-type": "application/octet-stream" },
  }, base);
}

/** Which task type a goal is, and which saved skills `robotId` should learn from (Muse, or the offline scout). */
export async function scoutPlan(goal: string, robotId: string, base: string = API_BASE): Promise<ScoutPlan> {
  const plan = await apiFetch<Partial<ScoutPlan>>("/api/library/scout", {
    method: "POST", body: JSON.stringify({ goal, robot_id: robotId }),
  }, base);
  // A backend older than the match fields answered with a single pick: read it as a match to confirm, with no alternatives.
  return { ...plan, match: plan.match ?? "unsure", alternatives: plan.alternatives ?? [], question: plan.question ?? null } as ScoutPlan;
}

/** Design a new task type from a description (Muse, or the offline designer) and add it to the task types. */
export function designTask(goal: string, base: string = API_BASE): Promise<DesignResult> {
  return apiFetch<DesignResult>("/api/tasks/design", { method: "POST", body: JSON.stringify({ goal }) }, base);
}

/** Make your run, skill or uploaded robot public or private. Without `confirm`, a change that carries other items
 * along fails with 409 and the plan in `ApiError.detail` (see backend services/sharing.py). */
export function changeVisibility(kind: SharedKind, id: string, visibility: Visibility, confirm = false): Promise<VisibilityPlan> {
  return apiFetch<VisibilityPlan>("/api/visibility", { method: "POST", body: JSON.stringify({ kind, id, visibility, confirm }) });
}

export function publishSkill(runId: string, base: string = API_BASE): Promise<ExperienceCapsule> {
  return apiFetch<ExperienceCapsule>("/api/skills", { method: "POST", body: JSON.stringify({ run_id: runId }) }, base);
}

export function startTransfer(
  sourceSkillId: string, targetRobotId: string, sceneSeed: number | null, reasoningMode: ReasoningMode,
  executeOn: ExecuteOn = "none", publish = false, base: string = API_BASE,
): Promise<RunRecord> {
  return apiFetch<RunRecord>("/api/transfers", {
    method: "POST",
    body: JSON.stringify({
      source_skill_id: sourceSkillId, target_robot_id: targetRobotId, scene_seed: sceneSeed, reasoning_mode: reasoningMode,
      execute_on: executeOn, publish,
    }),
  }, base);
}

const TERMINAL = new Set(["succeeded", "failed"]);
const POLL_MS = 2000;

/** Subscribe to a run's server-sent events. Returns an unsubscribe function.
 *
 * If the stream drops before the run finishes (a proxy timeout, a flaky network), it falls back to polling the run
 * record and replays any events it has not delivered yet, so a long run is never reported as unreachable. */
export function subscribeRun(
  runId: string,
  onEvent: (ev: RunEvent) => void,
  onDone: () => void,
  base: string = API_BASE,
): () => void {
  let delivered = 0;
  let stopped = false;
  let timer: ReturnType<typeof setTimeout> | null = null;
  const source = new EventSource(apiUrl(`/api/runs/${runId}/events`, base));
  const finish = () => {
    if (stopped) return;
    stopped = true;
    source.close();
    onDone();
  };
  const poll = async () => {
    if (stopped) return;
    try {
      const run = await apiFetch<RunRecord>(`/api/runs/${runId}`, undefined, base);
      run.events.slice(delivered).forEach(onEvent);
      delivered = run.events.length;
      if (TERMINAL.has(run.status)) return finish();
    } catch {
      // Keep trying: the run keeps going on the server even while this browser cannot reach it.
    }
    timer = setTimeout(() => void poll(), POLL_MS);
  };
  source.addEventListener("progress", (e) => {
    delivered += 1;
    onEvent(JSON.parse((e as MessageEvent).data));
  });
  source.addEventListener("done", finish);
  source.onerror = () => {
    source.close();
    if (!stopped && timer === null) void poll();
  };
  return () => {
    stopped = true;
    source.close();
    if (timer) clearTimeout(timer);
  };
}

/** Start a run and resolve with its final record once the SSE stream reports completion. */
export function runToCompletion(
  starter: () => Promise<RunRecord>,
  onEvent: (ev: RunEvent) => void,
  base: string = API_BASE,
): { done: Promise<RunRecord>; cancel: () => void } {
  let cancel = () => {};
  const done = starter().then(
    (queued) =>
      new Promise<RunRecord>((resolve, reject) => {
        cancel = subscribeRun(queued.run_id, onEvent, () => {
          apiFetch<RunRecord>(`/api/runs/${queued.run_id}`, undefined, base).then(resolve, reject);
        }, base);
      }),
  );
  return { done, cancel: () => cancel() };
}

/** Create an email + password account; the server signs you in (session cookie) on success. */
export function registerAccount(name: string, email: string, password: string): Promise<PublicUser> {
  return apiFetch<PublicUser>("/api/auth/register", { method: "POST", body: JSON.stringify({ name, email, password }) });
}

export function signInWithPassword(email: string, password: string): Promise<PublicUser> {
  return apiFetch<PublicUser>("/api/auth/signin", { method: "POST", body: JSON.stringify({ email, password }) });
}

/** Publish a blog post as the signed-in user (or as "Guest" when sign-in is off). */
export function createPost(post: BlogPostInput): Promise<BlogPost> {
  return apiFetch<BlogPost>("/api/blog", { method: "POST", body: JSON.stringify(post) });
}

/** Replace a post's title and text; only its author may. */
export function updatePost(postId: string, post: BlogPostInput): Promise<BlogPost> {
  return apiFetch<BlogPost>(`/api/blog/${encodeURIComponent(postId)}`, { method: "PUT", body: JSON.stringify(post) });
}

export function deletePost(postId: string): Promise<null> {
  return apiFetch<null>(`/api/blog/${encodeURIComponent(postId)}`, { method: "DELETE" });
}

/** HTTP 402 from the Library or an engine: the cloud feed or sharing needs a Nimbotics Cloud subscription (D117). */
export const PAYMENT_REQUIRED = 402;

async function goToStripe(path: string): Promise<void> {
  const link = await apiFetch<RedirectLink>(path, { method: "POST" });
  if (!isStripePage(link.url)) throw new Error("The payment page address did not look like Stripe's, so it was not opened.");
  window.location.assign(link.url);
}

/** Stripe Checkout for the signed-in visitor; the browser leaves for Stripe's own page. */
export function startCheckout(): Promise<void> {
  return goToStripe("/api/billing/checkout");
}

/** Stripe's Billing Portal: change card, see invoices, cancel. */
export function openBillingPortal(): Promise<void> {
  return goToStripe("/api/billing/portal");
}

