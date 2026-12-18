// Whether a page is shown inside the Nimbotics app (DECISIONS.md D125). No imports, so `node --test` can load it.
//
// The app's engine serves these same pages from its own address, so a page whose address is the engine's is in
// the app. There the Library's sign-in cookie is never sent (another site), so signing in goes through the browser.

/** True when the page at `origin` is served by the engine at `engineBase`. */
export function servedByEngine(origin: string, engineBase: string): boolean {
  try {
    return new URL(engineBase).origin === origin;
  } catch {
    return false;
  }
}

/** A page of the hosted site: a full address when in the app (it opens in the browser), a path on the site itself. */
export function sitePage(path: string, inApp: boolean, siteBase: string): string {
  return inApp ? `${siteBase}${path}` : path;
}

const MINUTE_MS = 60_000;

/** Whole minutes until a pairing ends (rounded up), 0 once it has ended or the time cannot be read. */
export function pairingLeft(expiresAt: string, now: number): number {
  const end = Date.parse(expiresAt);
  return Number.isNaN(end) || end <= now ? 0 : Math.ceil((end - now) / MINUTE_MS);
}
