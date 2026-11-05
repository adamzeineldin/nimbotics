// Where the Lab runs (DECISIONS.md D105). No imports, so `node --test` can load it without the Next toolchain.

/** The parts of `/api/health` this needs; older servers send neither field. */
export interface HealthLike {
  mode?: string;
  capabilities?: { simulate?: boolean };
}

export type Workspace = { kind: "site"; base: string } | { kind: "engine"; base: string } | { kind: "none" };

/** A server that does not say otherwise is a full server, which simulates (everything before D104). */
export function siteSimulates(health: HealthLike | null): boolean {
  return health !== null && health.capabilities?.simulate !== false;
}

/** The engine runs on the visitor's own computer, so only a loopback http address can be one. */
export function isLoopbackBase(base: string): boolean {
  try {
    const url = new URL(base);
    return url.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
  } catch {
    return false;
  }
}

/** A link stored on a run: an address on `base`, or a full address already (a run copied from the Library, D107). */
export function resolveUrl(path: string, base: string): string {
  if (/^https?:\/\//.test(path)) return path;
  return `${base}${path.startsWith("/") ? path : `/${path}`}`;
}

function isEngine(health: HealthLike | null): boolean {
  return health?.mode === "engine" && health.capabilities?.simulate === true;
}

/** The site when it simulates; else a running engine; else none (the Lab explains how to start one). */
export function pickWorkspace(site: HealthLike | null, engine: HealthLike | null, siteBase: string, engineBase: string): Workspace {
  if (siteSimulates(site)) return { kind: "site", base: siteBase };
  if (isLoopbackBase(engineBase) && isEngine(engine)) return { kind: "engine", base: engineBase };
  return { kind: "none" };
}
