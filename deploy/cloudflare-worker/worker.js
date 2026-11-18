// The front door of nimbotics.net (DECISIONS.md D120). Cloudflare's free plan cannot point a proxied hostname at
// Cloud Run (that needs a Host header rewrite, an Enterprise feature), so this Worker forwards every request to the
// Cloud Run service instead. It adds two headers the server trusts only together (backend/app/origin_secret.py):
//   x-nimbotics-origin     the shared secret; Cloud Run's own run.app address refuses requests without it
//   x-nimbotics-client-ip  the visitor's address, which this Worker's subrequest would not otherwise carry
// Settings: ORIGIN_URL (wrangler.toml) and ORIGIN_SECRET (`wrangler secret put ORIGIN_SECRET`).

const SECRET_HEADER = "x-nimbotics-origin";
const CLIENT_IP_HEADER = "x-nimbotics-client-ip";
const NO_BODY = new Set(["GET", "HEAD"]);

/**
 * @param {Request} request the visitor's request to nimbotics.net
 * @param {{ ORIGIN_URL?: string, ORIGIN_SECRET?: string }} env
 * @param {(request: Request) => Promise<Response>} [fetcher]
 * @returns {Promise<Response>} Cloud Run's answer, unchanged
 */
export async function forward(request, env, fetcher = fetch) {
  if (!env.ORIGIN_URL || !env.ORIGIN_SECRET) {
    return new Response("Nimbotics is being set up; try again in a minute.", { status: 503 });
  }
  const incoming = new URL(request.url);
  const target = new URL(incoming.pathname + incoming.search, env.ORIGIN_URL);
  const headers = new Headers(request.headers);
  headers.set(SECRET_HEADER, env.ORIGIN_SECRET);
  headers.delete(CLIENT_IP_HEADER);
  const visitor = request.headers.get("cf-connecting-ip");
  if (visitor) {
    headers.set(CLIENT_IP_HEADER, visitor);
  }
  const upstream = new Request(target, {
    method: request.method,
    headers,
    body: NO_BODY.has(request.method) ? null : request.body,
    // Redirects (sign-in, Stripe) go back to the browser as they are; the Worker never follows them.
    redirect: "manual",
    duplex: "half",
  });
  return fetcher(upstream);
}

export default {
  fetch(request, env) {
    return forward(request, env);
  },
};
