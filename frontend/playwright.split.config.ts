import { defineConfig, devices } from "@playwright/test";

// The Library / engine split (DECISIONS.md D104-D106): a `library` site on :8012 with sign-in on, the website on :3012,
// and a real `nimbotics-engine` on :7862, all on throwaway data. The site is first started once in full mode so its
// registry holds passports and one real public skill, as the real Library's does. The cloud settings, model key and controller are blanked.
const SITE_API = "http://127.0.0.1:8012";
const ENGINE = "http://127.0.0.1:7862";
const DATA = "../.e2e-split-data";
const BLANK = "MODEL_API_KEY= NIMBOTICS_URSIM_BRIDGE_URL= GOOGLE_CLIENT_ID= GITHUB_CLIENT_ID= NIMBOTICS_APP_URL= DATABASE_URL= DATABASE_URL_POOLED= NIMBOTICS_S3_ENDPOINT= NIMBOTICS_S3_BUCKET=";
// A test-only value: it just turns sign-in on, so these tests prove the engine does not need it.
const SITE_ENV = `${BLANK} NIMBOTICS_VERIFIER_KEY=e2e-split-verifier-key NIMBOTICS_SESSION_SECRET=e2e-split-test-secret NIMBOTICS_DB_PATH=${DATA}/site.db NIMBOTICS_ARTIFACT_DIR=${DATA}/site-artifacts NIMBOTICS_UPLOAD_DIR=${DATA}/site-uploads`;
const SEED = `.venv/bin/python -c "from fastapi.testclient import TestClient; from app.main import create_app; c = TestClient(create_app(mode='full')); c.__enter__(); c.__exit__(None, None, None)" && .venv/bin/python scripts/discover_skill.py --seed 42 --publish`;

export default defineConfig({
  testDir: "./e2e-split",
  fullyParallel: false,
  workers: 1,
  timeout: 240_000,
  expect: { timeout: 30_000 },
  reporter: [["list"]],
  use: { baseURL: "http://127.0.0.1:3012", trace: "retain-on-failure", ...devices["Desktop Chrome"] },
  webServer: [
    {
      // export: a prefix like `A=1 cmd1 && cmd2` covers only cmd1, and the seed must never see the real .env's registry.
      command: `rm -rf ${DATA} && mkdir -p ${DATA} && cd ../backend && export ${SITE_ENV} && ${SEED} && NIMBOTICS_MODE=library .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8012`,
      url: `${SITE_API}/api/health`,
      timeout: 180_000,
      reuseExistingServer: false,
    },
    {
      // The checkout's own models, named explicitly: an engine's default is to download them into its home (D110).
      command: `rm -rf ../.e2e-split-engine && cd ../backend && ${BLANK} NIMBOTICS_LIBRARY_URL=${SITE_API} NIMBOTICS_MENAGERIE_DIR="$PWD/app/data/menagerie" .venv/bin/python -m app.engine_cli --port 7862 --home ../.e2e-split-engine`,
      url: `${ENGINE}/api/health`,
      timeout: 180_000,
      reuseExistingServer: false,
    },
    {
      // Built as if the installer were published, so the tests check its lines; the default e2e site checks the
      // source steps a build without the flag shows (lib/engineInstall.ts, D113).
      command: `NEXT_DIST_DIR=.next-split NEXT_PUBLIC_ENGINE_INSTALLER=published NEXT_PUBLIC_API_BASE=${SITE_API} NEXT_PUBLIC_ENGINE_BASE=${ENGINE} npx next build && NEXT_DIST_DIR=.next-split npx next start -p 3012 -H 127.0.0.1`,
      url: "http://127.0.0.1:3012",
      timeout: 240_000,
      reuseExistingServer: false,
    },
  ],
});
