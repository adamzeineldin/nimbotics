import { existsSync, readdirSync } from "node:fs";
import { isAbsolute, resolve } from "node:path";
import { defineConfig, devices } from "@playwright/test";

// The whole path with an INSTALLED engine (installer audit T8): the engine is the one a real install.sh run put on
// this computer, started by its own launcher with a clean environment, beside a library-mode site from this checkout
// on throwaway data. Nothing here installs, publishes or contacts the hosted site.
//   NIMBOTICS_E2E_ENGINE       the installed launcher: <home>/.nimbotics/bin/nimbotics-engine
//   NIMBOTICS_E2E_ENGINE_HOME  this run's engine data folder (copy the installed models/ into it to skip downloads)
//   NIMBOTICS_E2E_DATA         a new or empty folder for the site's data
// Default: the e2e-split tests on http://127.0.0.1:3012, one browser per run (--project chromium or firefox), since
// the tests build on one engine's state.
// NIMBOTICS_E2E_HTTPS=1: the site as the cloud image serves it (a static export from the API's own origin) behind
// https on :3443, and the engine on its default address. --project safari checks Safari's message there;
// --project chromium-https shows the same page reaching the same engine from Chromium.

function required(name: string): string {
  const value = process.env[name];
  if (!value || !isAbsolute(value)) throw new Error(`Set ${name} to an absolute path (see playwright.installed.config.ts).`);
  return value;
}

/** Single-quoted for sh: the installed home may contain spaces. */
function q(value: string): string {
  return `'${value.split("'").join(`'\\''`)}'`;
}

const ENGINE_LAUNCHER = required("NIMBOTICS_E2E_ENGINE");
const ENGINE_HOME = required("NIMBOTICS_E2E_ENGINE_HOME");
const DATA = required("NIMBOTICS_E2E_DATA");
// Checked once, before the servers start: test workers load this file again after the site has filled the folder.
const IN_WORKER = process.env.TEST_WORKER_INDEX !== undefined;
if (!IN_WORKER && existsSync(DATA) && readdirSync(DATA).length > 0) {
  throw new Error(`NIMBOTICS_E2E_DATA must be new or empty: ${DATA}`);
}

const HTTPS = process.env.NIMBOTICS_E2E_HTTPS === "1";
const SITE_API = "http://127.0.0.1:8012";
const HTTPS_SITE = "https://127.0.0.1:3443";
const HTTP_WEB = "http://127.0.0.1:3012";
// The e2e-split tests expect the engine on :7862; the static export uses the engine's default address (lib/api.ts).
const ENGINE_PORT = HTTPS ? 17860 : 7862;
const SITE_ORIGIN = HTTPS ? HTTPS_SITE : HTTP_WEB;
const EXPORT_DIR = resolve(__dirname, "out");

const BLANK = "MODEL_API_KEY= NIMBOTICS_URSIM_BRIDGE_URL= GOOGLE_CLIENT_ID= GITHUB_CLIENT_ID= NIMBOTICS_APP_URL= DATABASE_URL= DATABASE_URL_POOLED= NIMBOTICS_S3_ENDPOINT= NIMBOTICS_S3_BUCKET=";
const SITE_ENV = `${BLANK} NIMBOTICS_VERIFIER_KEY=e2e-split-verifier-key NIMBOTICS_SESSION_SECRET=e2e-split-test-secret ` +
  `NIMBOTICS_DB_PATH=${q(`${DATA}/site.db`)} NIMBOTICS_ARTIFACT_DIR=${q(`${DATA}/site-artifacts`)} ` +
  `NIMBOTICS_UPLOAD_DIR=${q(`${DATA}/site-uploads`)}${HTTPS ? ` NIMBOTICS_WEB_DIR=${q(EXPORT_DIR)}` : ""}`;
const SEED = `.venv/bin/python -c "from fastapi.testclient import TestClient; from app.main import create_app; c = TestClient(create_app(mode='full')); c.__enter__(); c.__exit__(None, None, None)" && .venv/bin/python scripts/discover_skill.py --seed 42 --publish`;
// export: a prefix like `A=1 cmd1 && cmd2` covers only cmd1, and the seed must never see the real .env's registry.
const SITE = `mkdir -p ${q(DATA)} && cd ../backend && export ${SITE_ENV} && ${SEED} && ` +
  "NIMBOTICS_MODE=library .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8012";
// As the cloud image builds its pages (deploy/Dockerfile): the API on the same origin, the engine at its default.
// Both sites are built as if the installer were published, so the tests see its lines (lib/engineInstall.ts, D113).
const STATIC_EXPORT = "NEXT_OUTPUT=export NEXT_DIST_DIR=out NEXT_PUBLIC_API_BASE= NEXT_PUBLIC_ENGINE_INSTALLER=published " +
  "NEXT_TELEMETRY_DISABLED=1 npx next build";
// Only what a person's terminal would have, plus where the Library is and which site may call the engine.
const ENGINE = `env -i HOME=${q(ENGINE_HOME)} PATH=/usr/bin:/bin NIMBOTICS_HOME=${q(ENGINE_HOME)} ` +
  `NIMBOTICS_LIBRARY_URL=${SITE_API} NIMBOTICS_SITE_ORIGIN=${SITE_ORIGIN} ${q(ENGINE_LAUNCHER)} --port ${ENGINE_PORT}`;
const TLS = `${DATA}/tls`;
const MAKE_CERT = `mkdir -p ${q(TLS)} && openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=127.0.0.1 ` +
  `-addext subjectAltName=IP:127.0.0.1 -keyout ${q(`${TLS}/key.pem`)} -out ${q(`${TLS}/cert.pem`)} 2>/dev/null`;

const engineServer = { command: ENGINE, url: `http://127.0.0.1:${ENGINE_PORT}/api/health`, timeout: 240_000, reuseExistingServer: false };

const httpServers = [
  { command: SITE, url: `${SITE_API}/api/health`, timeout: 180_000, reuseExistingServer: false },
  engineServer,
  {
    command: `NEXT_DIST_DIR=.next-split NEXT_PUBLIC_ENGINE_INSTALLER=published NEXT_PUBLIC_API_BASE=${SITE_API} NEXT_PUBLIC_ENGINE_BASE=http://127.0.0.1:${ENGINE_PORT} ` +
      "npx next build && NEXT_DIST_DIR=.next-split npx next start -p 3012 -H 127.0.0.1",
    url: HTTP_WEB, timeout: 240_000, reuseExistingServer: false,
  },
];

const httpsServers = [
  { command: `${STATIC_EXPORT} && ${SITE}`, url: `${SITE_API}/api/health`, timeout: 300_000, reuseExistingServer: false },
  engineServer,
  {
    command: `${MAKE_CERT} && node e2e-installed/https-proxy.mjs 3443 8012 ${q(TLS)}`,
    url: `${HTTPS_SITE}/api/health`, ignoreHTTPSErrors: true, timeout: 300_000, reuseExistingServer: false,
  },
];

const httpsUse = { baseURL: HTTPS_SITE, ignoreHTTPSErrors: true };

export default defineConfig({
  fullyParallel: false,
  workers: 1,
  timeout: 240_000,
  expect: { timeout: 30_000 },
  reporter: [["list"]],
  use: { trace: "retain-on-failure" },
  projects: HTTPS
    ? [
        { name: "safari", testDir: "./e2e-installed", use: { ...devices["Desktop Safari"], ...httpsUse } },
        { name: "chromium-https", testDir: "./e2e-installed", use: { ...devices["Desktop Chrome"], ...httpsUse } },
      ]
    : [
        { name: "chromium", testDir: "./e2e-split", use: { ...devices["Desktop Chrome"], baseURL: HTTP_WEB } },
        { name: "firefox", testDir: "./e2e-split", use: { ...devices["Desktop Firefox"], baseURL: HTTP_WEB } },
      ],
  webServer: HTTPS ? httpsServers : httpServers,
});
