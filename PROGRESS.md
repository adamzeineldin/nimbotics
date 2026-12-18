# Progress

Legend: ✅ done & verified · 🟡 partial · ⬜ not started

## M0 — Environment & scaffold ✅ (2026-10-26)
- ✅ Env: macOS 26.6 arm64 (M4 Max), Python 3.13.6 venv, Node 24.7, MuJoCo 3.17.0.
- ✅ Menagerie pinned at `f3b6013` (Panda + UR5e sparse checkout) via `backend/scripts/fetch_models.sh`.
- ✅ Backend (FastAPI/Pydantic/SQLAlchemy) and frontend (Next.js 16.4, Tailwind 4) scaffolded.
- ✅ `make smoke` passes: both robots step under `mj_step`, offscreen renders PNG + MP4.
- ✅ Frontend shows live backend health (MuJoCo version, reasoning mode).
- **Gate met.**

## M1 — Two robots, movement, passports ✅ (2026-10-26)
- ✅ Arm joints / actuators / EE site discovered from the model (Panda 7 DOF, UR5e 6 DOF; finger joints excluded).
- ✅ Joint jog: commanded +0.350 rad, measured +0.3495 rad on both robots (smoke script).
- ✅ IK reach executed in physics: endpoint error 0.5 mm (Panda), 0.2 mm (UR5e), 0 contacts (smoke target).
- ✅ Passports with provenance, sampled workspace (3000 samples), IK probes (Panda 24/24, UR5e 23/24), cached in SQLite.
- ✅ Frontend: Overview, Robot Fleet (comparison table, passport, joint limits, workspace plot, live motion check with SSE + MP4), Run History.
- ✅ 42 backend tests pass (FK vs mj_forward, Jacobian vs finite differences, IK, physics reach, obstacle detection, honest failure, API/SSE).
- **Gate met:** both robots move as commanded in MuJoCo; passport fields come from the loaded model.

## M2 — Source skill discovery ✅ (2026-10-26)
- ✅ Task frame + seeded scene family `wall_reach_v1` (wall on the floor between start and target); per-robot placement.
- ✅ Route search: 4 route classes (direct / over / near_side / far_side) × clearances {4, 8, 12 cm} = 10 candidates.
  Each: densified task-space IK tracking with continuity check → dense kinematic collision screening →
  measured link-obstacle clearance (`mj_geomDistance`, ≥ 10 mm) → physics rollout of the top 3 by cost.
- ✅ Rejections recorded with reasons. Seed 42 (Panda): direct + 5 side routes collide, 2 have < 10 mm
  clearance, `over@0.08` and `over@0.12` verified; `over@0.08` selected; endpoint error 0.72 mm, 0 contacts.
  Seed 7 (live from UI): 3 verified, `far_side@0.12` selected, 0.57 mm, 0 contacts.
- ✅ Winner re-executed in a fresh simulation with rendering; must reproduce the rollout (|Δerror| < 1 mm).
- ✅ Experience Capsule v1.0 (task-frame waypoints + executed trace, strategy, candidate outcomes, provenance,
  validation). Drafted on success, published only via explicit `POST /api/skills`; failed or non-discover runs → 409.
- ✅ APIs: `POST /api/runs/discover`, `GET/POST /api/skills`, `GET /api/skills/{id}` (ancestors/children);
  passport `obstacle_aware_reach` becomes `verified_in_sim` only from published skills.
- ✅ UI: Transfer Lab (source side: seed, Discover, stepper, live log, video, Publish; candidate route
  diagrams + cards), Skill Library. Target side is visibly disabled until M3.
- ✅ 70 backend tests pass (incl. M2 gate test); `scripts/discover_skill.py` headless demo.
- **Gate met:** on fixed seed 42 the Panda moves to the target in MuJoCo with zero obstacle contacts and the capsule is stored in the registry.
- Observed: across seeds 1–5 and 42, `over` routes are always feasible for both robots — this scene family is
  easy; harder variants are needed for a meaningful evaluation (M6).

## M3 — Cross-robot transfer ✅ (2026-10-26) — GO
- ✅ `POST /api/transfers` → run: `retrieving` (capsule from registry) → `profiling` (task re-placed in UR5e
  base frame) → `checking` (compatibility vs UR5e passport: validation, 7→6 DOF, EE, scene, reach %) →
  `proposing` (candidates ordered by source experience) → kinematic evaluation → physics rollouts in prior
  order (same budget of 3 as discovery) → first verified selected → rendered execution + verify.
- ✅ Prior order: capsule strategy → same route class at nearest clearances → source's other verified routes
  → source-feasible → source clearance failures → source collisions.
- ✅ UR5e solves its own 6-DOF IK from task-frame geometry; capsules contain no joint vectors (tested).
- ✅ Adaptation capsule: `parent_skill_id`, `lineage`, `transferred_from_robot`, `source_strategy`,
  `strategy_preserved`, `prior_rank_of_selected`; published via the same explicit publish step.
- ✅ Measured results (UR5e, offline planner):
  - seed 42, source `over@0.08` → UR5e `over@0.08` (prior #1, preserved), 0.62 mm, 0 contacts, 1st rollout succeeded.
  - seed 7, source `far_side@0.12` → all far-side candidates collide on UR5e (forearm/wrist vs wall) →
    `over@0.08` (prior #4, adapted), 0.64 mm, 0 contacts.
  - held-out scene seed 3 from the seed-42 skill → `over@0.08` (prior #1), 0.68 mm, 0 contacts.
- ✅ Reproducible: re-running a transfer gives identical selection, start pose and endpoint error (tested).
- ✅ UI: Transfer Lab split screen (Panda replay | UR5e live), skill selector, same/new scene, compatibility,
  adaptation summary, Publish Adaptation, per-robot candidate tabs with prior rank; Skill Library lineage.
- ✅ 77 backend tests pass (incl. M3 gate); `scripts/transfer_demo.py`.
- **Gate met:** UR5e executes a transferred strategy; joint arrays are never shared; runs reproduce from stored seed.

## M4 — Collective Imagination & Meta API ✅ (2026-10-27) — Meta exercised only against mocks
- ✅ `ReasoningProvider` contract (`propose_strategies`, `revise_strategy`); proposals are candidate ids from a
  fixed vocabulary, validated server-side (unknown ids dropped, omitted ids appended in offline order).
- ✅ `OfflinePlanner`: source-experience prior; after a failed future it demotes that route class.
- ✅ `MetaMuseProvider` (muse-spark-1.3, `POST https://api.meta.ai/v1/chat/completions`, formats checked against
  dev.meta.ai docs on 2026-10-26): bounded read-only tools `inspect_robot`, `inspect_skill`, `check_candidate`,
  `summarize_failure` + terminal `submit_ranking`; `parallel_tool_calls=false`; ≤4 tool rounds then forced
  `json_schema` answer; ≤1 revision; max_tokens 1200; token usage + estimated cost recorded; key never logged.
  Any Meta error → offline fallback, recorded as `fallback_error`; `model_used` stays null.
- ✅ Collective Imagination (`imagination.py`): futures simulated in provider order within the physics budget (3),
  each from a fresh reset; per-future outcome, EE trace (task frame) and rendered final-state thumbnail.
- ✅ Run records `results.reasoning`: provider requested/used, proposals, calls, tokens, cost, offline expected
  selection (+ basis: physics or kinematic estimate), `changed_selection_vs_offline`.
- ✅ API: `reasoning_mode: "offline" | "meta"`; meta without `MODEL_API_KEY` → 409 (never silently substituted).
- ✅ UI: reasoning selector (Meta disabled + labelled when no key), provider badge, Collective Imagination panel
  (future thumbnails, reasoning trace, model-changed-selection), route diagram draws MuJoCo traces for futures.
- ✅ 92 backend tests (15 new: request format, tool loop, id validation, forced JSON final round, error →
  fallback, mocked model changing selection with cost accounting).
- **Gate met (offline):** candidate predictions and the final run are captured from MuJoCo; model usage is
  evidenced per run, and every run so far is marked offline because no key is configured.
- ⚠️ No real Meta call has been made (no `MODEL_API_KEY`). Live behaviour of tool calling + `json_schema` on
  muse-spark-1.3 is unverified until a key is added; the adapter falls back honestly if the format differs.

## M5 — Full Control Center ✅ (2026-10-27)
- ✅ Presentation mode (`/present`, **▶ Present** in the header): 5 scenes (Discover, Publish, Passports, Imagine,
  Adapt), chrome-less 16:9 layout, keyboard ←/→/space.
  - **Replay recorded**: latest real chain from `GET /api/demo/story` (selects existing runs/capsules only; failed
    transfers never used); badge shows recording time.
  - **Run live**: one click runs discover (seed 7) → publish → transfer → publish and auto-advances; verified in
    the browser: ~20 s end to end, new capsules published with lineage. Failures stop the show with the reason.
  - Clips play at 0.5×, labelled “0.5× speed · simulated time”.
- ✅ Capture-ready renders: 960×540 clips, graphite sky/floor (visual-only texture change; offscreen framebuffer
  set to 1280×720). A run that crashed before this fix is kept in history as failed with its error.
- ✅ Run History: type filter, robots/skill/planner·model/seed/candidates columns, evidence drawer with
  replay, prior-ranked candidates, provider badge, registry lineage graph, event log.
- ✅ Overview: skills / adaptations / transfers counts, activity list with model used, Presentation + Transfer Lab CTAs.
- ✅ Error states: app-wide “backend unreachable” banner with recovery hint; empty states on every list.
- ✅ `docs/DEMO_SCRIPT.md` with scene-by-scene accurate claims.
- ✅ 96 backend tests (demo-story chain selection, failed-transfer exclusion).
- **Gate met:** the whole A→B story runs from the web UI (live or replay) with no terminal after startup.
- Not done: automated browser (Playwright) UI tests — planned with M6 end-to-end checks.

## M6 — Evaluation, docs, UI tests ✅ (2026-10-27)
- ✅ Second scene family `wall_roof_v1` (shorter wall + roof slab). Probed first: original gap made every scene
  infeasible for both robots; widened the gap once for solvability (documented).
- ✅ Evaluation harness (`evaluation.py`, `benchmark.py`): dev library from Panda on seeds 0–9 (not published),
  UR5e on held-out seeds 100–109 × 2 families; nearest-capsule retrieval; variants `baseline_no_sharing`,
  `retarget_only`, `nimbotics_offline` with matched budgets (≤3 rollouts, same start, same candidate set,
  lazy evaluation); raw rows, per-family/all/common summaries, paired per-scene comparison. `nimbotics_meta` not run.
- ✅ `POST/GET /api/benchmarks`; `make benchmark` writes `docs/EVALUATION_RESULTS.md` from the stored run.
- ✅ Measured (run `run_20261027_004624_6244c9`, deterministic on re-run): success 17/20 baseline, 10/20 retarget,
  17/20 Nimbotics. Nimbotics fewer kinematic evaluations on 11 scenes, more on 6 (negative transfer on the roof
  family, median 10 vs 7). See `docs/EVALUATION.md`.
- ✅ Evaluation page: generated findings (including losses), summary by subset, per-scene strip chart, protocol,
  dev library, raw rows, “Run benchmark”.
- ✅ Playwright: 7 UI tests on an isolated stack (backend :8011 temp DB, production build in `.next-e2e` :3011):
  overview, passports, full discover→publish→transfer→publish flow, presentation replay, failed-run display,
  benchmark page, offline banner — all pass. `make e2e`.
- ✅ 104 backend tests pass.
- **Gate met:** tests pass end to end; benchmark summary includes raw runs, actual numbers and limitations.
- Not done: fresh-clone startup check (M7), Meta evaluation (needs key + approval).

## M7 — Record & finalize 🟡 (engineering done 2026-10-27; recording and submission are yours)
- ✅ Deadline verified on dev.meta.ai: **Nov 4, 2026, 9:00 PM ET**. Official Rules (video length, fields,
  repo/license, asset rules) were not publicly reachable → `docs/SUBMISSION.md` checklist.
- ✅ Fresh-clone check on a copy of exactly the committable files (no venv/node_modules/models):
  `make setup` → `make smoke` (PASS both) → `make test` (104 passed) → `make e2e` (7 passed). ~1 min with warm
  pip/npm caches; a cold machine will take longer.
- ✅ Stability: `make demo-check` — seed 7 and seed 42 chains, 5 repeats each in a throwaway registry, identical
  selections and errors every time (seed 7: Panda far_side@0.12 0.57 mm → UR5e over@0.08 0.64 mm), ~1.9 s per chain.
- ✅ Recording stack: `make demo-seed` (clean demo registry from real runs) + `make demo` (production build,
  no dev badge, demo registry only). Clips fixed to exact 960×540 (were being resized to 544).
- ✅ Screenshots of every screen in `assets/screenshots/` (generated from the demo stack); README shows them.
- ✅ `docs/DEMO_SCRIPT.md` recording checklist + evaluation scene; `docs/SUBMISSION.md`.
- ⬜ Read Official Rules in the portal; choose track/theme; add a LICENSE.
- ✅ Meta Model API live (2026-10-29, key in git-ignored `.env`, model `muse-spark-1.3-contributor`).
  - First live transfers exposed: the model spent every tool round inspecting, never called `submit_ranking`,
    and the forced final round returned prose / an empty answer (reasoning used the whole `max_tokens`).
    Runs fell back to offline honestly, but the billed calls were dropped from the run record.
  - Fixed: `reasoning_effort="low"`, 2 tool rounds (was 4), explicit JSON-only final message + `strict`
    schema, tolerant JSON extraction, billed calls/tokens/cost recorded even on fallback (`model_requested`).
  - Verified live: `run_20261029_201106_c3fd94` (Panda seed-7 far_side skill → UR5e): Muse ranked
    over@0.08, over@0.12 first ("only these are kinematically feasible… lower cost first"); executed over@0.08,
    0.64 mm, 0 contacts; 3 calls, 7,349 in / 926 out tokens, $0.00092. Same selection as offline (offline reaches
    it as prior #4 after skipping 3 infeasible candidates), so `changed_selection_vs_offline=false`.
  - Total live spend so far ≈ $0.006 (2 connectivity calls + 4 transfer runs, 3 of which fell back before the fix).
- ⬜ Record the 2–3 min video and submit.

## UI design handoff ✅ (2026-10-28)
- ✅ Read `design_handoff_nimbotics_ui/IMPLEMENTATION.md` and `README.md`; opened the clickable HTML prototype in a browser.
- ✅ Implemented in the requested order: theme/fonts → shell → landing/ParticleArm → routes → shared UI.
  - IBM Plex Sans / Mono, light-default handoff palette, persisted light/dark toggle, square panels and cards,
    underlined navigation, live backend health and existing offline/simulation-only notices.
  - Canvas particle arm port replaces ParticleHand. Includes assembly, cursor-memory particles, future-pose
    ghosts, theme-aware colors, resize/unmount cleanup, and a static reduced-motion rendering.
  - Fleet uses backend snapshots and passport metrics. History has type/status filters, selectable replay cards
    and a split evidence viewer. Skills have search, selected detail and a keyboard-accessible memory graph.
  - Transfer retains discover/publish/transfer/publish workflows, accepts a selected skill link, and compares
    model-derived joint ranges. Evaluation retains generated findings/raw rows and adds backend-derived KPIs.
  - Shared panels, status dots and metric grids match the handoff. Fixed narrow-screen passport overflow and
    light-theme video-label contrast; `/present` retains its existing chrome-less flow.
- ✅ No prototype placeholder robots, successes, GPU-hours, storage totals, predicted transfer success or fit
  scores were introduced. All reported measurements and graph connections come from backend records.
- ✅ Checks after each step (full isolated browser stack each time):

  | Step | `make test` | `make smoke` | `npm run e2e` |
  |---|---|---|---|
  | Theme and fonts | 104 passed | Both robots PASS | 7 passed |
  | Shell | 104 passed | Both robots PASS | 8 passed |
  | Landing and ParticleArm | 104 passed | Both robots PASS | 8 passed |
  | Routes | 104 passed | Both robots PASS | 9 passed |
  | Shared UI, final revisions | 104 passed | Both robots PASS | 10 passed |

- ✅ Added browser coverage for theme persistence, history status filters, skill search, keyboard graph selection,
  and all redesigned routes at a narrow viewport with reduced motion. The initial narrow-screen failure was
  repaired and the complete suite rerun successfully. `npm run lint` and a separate production build also pass.
- ✅ Refreshed `assets/screenshots/` using `frontend/scripts/screenshots.mjs` against a production build and an
  isolated copy of real recorded test runs. Added memory graph, run evidence, dark landing and mobile views.
- Backend test runs retain the existing Starlette/httpx deprecation warning; no test failures remain.

## Skill librarian 🟡 (steps 1–3 of 4 done 2026-10-29, branch `feat/skill-librarian`)
- ✅ Step 1 — offline librarian backend: `services/librarian/offline.py` organizes published capsules by fixed
  rules into a stored `LibraryReport` (collections by scene family × route class; duplicates = same robot, identical
  task geometry and strategy, earliest kept; gaps = robot missing a scene family / original never adapted on another
  robot; one transfer suggestion per untransferred original). Read-only over skills; suggestions are not executed.
- ✅ API: `POST /api/library/reports` (offline only), `GET /api/library/reports/latest`, `GET /api/library/reports/{id}`;
  `library_reports` table in the registry. 11 new tests (119 backend total), `make smoke` PASS. No model calls.
- ✅ Preview on a copy of the dev registry: 11 skills = 3 distinct skills + 8 duplicates; one gap — Panda
  `over@0.08` on seed 42 has no UR5e adaptation.
- ✅ Step 2 — Muse librarian (`services/librarian/muse.py`): facts still come from the offline rules; Muse only
  adds a summary, per-collection notes and a suggestion order + rationale (model-written, labelled). Read-only tools
  `inspect_skill`, `compare_skills`; 1 tool round + forced JSON answer, low reasoning effort. Unknown ids dropped and
  noted; text length-capped; text implying hardware/physical/real-world results is dropped (simulation-only).
  Failure → offline report stored with `fallback_error` and the billed calls. `POST /api/library/reports
  {"provider": "meta"}` (409 without key). Shared Meta tool loop extracted to `reasoning/meta_client.py`
  (transfer provider unchanged in behaviour). 10 mocked tests; full suite verified to make no real Meta calls.
- ✅ One live check (2026-10-29): `lib_20261029_202931_e5fcbd`, 1 call, 2,891 in / 682 out tokens, $0.00043.
  Muse ranked the one real gap (Panda seed-42 `over@0.08` → UR5e) and wrote sensible notes, but described
  results as "Panda hardware" / "UR hardware". That report is kept as recorded (pre-guard); the prompt and the
  hardware-claim guard were added afterwards and are covered by tests, not by a second paid call.
- ✅ Step 3 — "Librarian" tab in the Skill Library (`components/library/`): shows the latest report; "Organize
  library" with Offline rules (default, free) or Meta Muse Spark (disabled without a key). Provider badge, model
  usage/cost line, stats from the report, suggestions linking to the Transfer Lab ("not executed"), collections,
  duplicates ("skills are kept as published"), gaps; model text marked "model-written"; skill chips open the skill.
  Verified in the browser on the dev registry (desktop, 375 px, dark theme; no console errors).
- ✅ e2e: new librarian test (offline only, skills unchanged). The isolated e2e backend now runs with
  `MODEL_API_KEY` blanked: with the key in `.env` the header label changed and the transfer test failed, and UI
  tests must never spend credits. 11 Playwright tests pass; 129 backend tests; smoke PASS.
- ⬜ Step 4 — docs, e2e.


## URSim controller execution 🟡 (2026-10-29, branch `feat/ursim-execution`)
- ✅ URSim e-Series 5.26.3 (UR5e) runs on this Mac under amd64 emulation: ~30 s boot, ~1.5 GB RAM. `ur_rtde` 1.6.5
  has no macOS wheels, so it runs in a Linux container (`backend/ur_bridge`, `make ursim-up`).
- ✅ Frames: joint zeros/order match the Menagerie UR5e; the controller base frame is the Menagerie base body rotated
  180° about z. TCP agrees within 1.1 mm at 4 configurations (declared in `robot_catalog.py`, regression test).
- ✅ Transfer option `execute_on: "ursim"`: after MuJoCo verification the path is retimed with the MuJoCo speed rule,
  streamed (moveJ approach, 125 Hz servoJ, final pose held) and stored as `results.controller_execution` with
  checks. It never changes run status or the capsule. `GET /api/controller/status`; Transfer Lab checkbox + panel.
- ✅ 26 new tests with a fake controller behind `httpx.MockTransport` (no URSim/ur_rtde/network): bridge input
  checks, safety refusal, protective stop, pacing, final hold, frame regression, unreachable bridge, transfer
  integration. Backend suite 155 passed.
- ✅ Live (dev registry, offline planner, no model calls): Librarian gap `skill_reach_over_c2513e` → UR5e.
  - `run_20261030_033654_dfc601`: URSim step **failed** honestly. 211 samples were sent in 0.92 s (ur_rtde
    `waitPeriod` paces at 500 Hz) and `servoStop` cut the lagging arm short: 0.30 rad final error, 188 mm from
    target. Kept as recorded.
  - Fixed: own-clock pacing and holding the final pose.
  - `run_20261030_033905_195f82`: **succeeded**. Controller TCP was 0.59 mm from the target and 0.49 mm from
    MuJoCo FK; final joint error 0.08 mrad; 2.43 s on the controller for a 1.69 s path; all 6 checks pass.
- ⬜ Not physical: URSim has no obstacle, payload or real dynamics. A borrowed physical UR e-Series arm would use the
  same bridge (`UR_HOST`); untested.

## Real robot data, How it works, cloud image 🟡 (2026-10-30, branch `feat/ursim-execution`)
- ✅ DROID import: 8 real Franka Panda episodes (`lerobot/droid_100`@87301a2d2e99, MIT), end-effector positions at
  15 Hz, selection rule recorded in the file (D64). 82 of 100 episodes stay above the base plane; the first 8 with a
  task description, 5–20 s and >= 0.4 m of motion are kept.
- ✅ Real replays (`POST /api/real-data/replays`, run type `real_replay`): the robot stands where the recording robot
  stood, re-solves the path with its own IK, executes in MuJoCo paced to the recorded duration, and is measured
  against the real path (10 mm limit). Optional URSim step (shared with transfers).
  - First probe at 1 rad/s: every replay failed at 30–70 mm (corners cut, sparse trace). Paced to real timing:
    Panda 8/8 pass (3.3–6.7 mm); UR5e 2/8 pass (7.3, 9.6 mm), 6 fail at 10.1–14.1 mm, recorded as failed.
- ✅ Website: Real Data page (recorded vs simulated path plots, replay, step log), How it works page (pipeline,
  evidence legend, live server status), evidence tags, new nav, footer no longer says "simulation only" for
  everything.
- ✅ Cloud mode: static export served by the API (`NIMBOTICS_WEB_DIR`), queued-job cap (429), one-container image
  `deploy/Dockerfile` (URSim + bridge + API + site, uid 1000, :7860), `deploy/push_space.sh` for Hugging Face.
- ✅ Cloud image built and run locally (amd64 emulated, 6.5 GB): site + API on :7860 as uid 1000; demo registry
  seeded at build (motion checks, seed-7 chain, benchmark all succeeded). URSim self-configures in ~25 s after its
  dashboard is up (safety confirmed, powered on, brakes released, Remote via xdotool; `/api/controller/status` ready).
  - First run: URSim's controller restart hung on a zombie (`killall -w`) because uvicorn was PID 1 → `tini`.
  - `run_20261030_190913_786823` in the container: DROID episode 22 (“Use the duster to wipe the whiteboard”) on the
    UR5e, max deviation 7.3 mm (pass), then URSim: TCP 0.91 mm from target, 0.54 mm from MuJoCo, 14.8 s.
- ✅ Tests: 171 backend, 14 Playwright.
- ⬜ Hugging Face Spaces refused the Space (HTTP 402: Docker Spaces need PRO since 2026). Free host instead: GitHub
  Codespaces (`.devcontainer/`, `deploy/codespace.sh`, D68); `deploy/push_space.sh` stays for a later switch.
- ✅ Live on GitHub Codespaces (2026-10-31): codespace `agentnet-demo` (created before the rename) (4-core, 16 GB), image built in ~8 min, port
  7860 public. URSim self-configured (ready, Remote, NORMAL). `run_20261031_182656_61b523` over the public link:
  DROID episode 22 on the UR5e, max deviation 7.3 mm (pass), then URSim: TCP 0.92 mm from target, 0.54 mm from
  MuJoCo, 1802 samples at 125 Hz, no protective stop. Wall clock 154 s.

## How it works rewrite ✅ (2026-10-31)
- Beginner-first How it works page (`frontend/components/how/`): the idea in four steps, the wall task with a side/top
  sketch, a "What is a seed?" box, five steps each with a collapsible technical detail, the four evidence labels in
  plain words, a 16-term glossary, a quick start and the live server status (plain wording; raw detail as tooltip).
  Landing page and colour scheme unchanged. Tests: 14 Playwright.
- ✅ Site-wide plain language: one glossary (`frontend/lib/glossary.ts`) feeds the How it works list and `<Term>` "?" hints
  (seed, route ranking, URSim, imagination, endpoint error, path deviation, passport, skill, benchmark, DROID). Shared
  `PageHeader` with a plain one-line intro on every page. Evaluation uses plain approach names and column headers
  (raw ids kept beside them). Fleet cards side by side. Tests: 15 Playwright.

## Bigger fleet, sign-in, simpler pages ✅ (2026-10-31)
- ✅ Fleet catalog: UR10e, KUKA iiwa 14, xArm 7, Lite 6, FR3 from the pinned Menagerie commit (`fetch_models.sh`).
  Probe runs before inclusion: UR10e/iiwa 14/xArm 7/FR3 passed discover (seeds 42, 7) and transfer from a Panda skill
  (same and new layout), endpoint error 0.5–1.2 mm; Lite 6 failed 3 of 4 (kept); Gen3 and Sawyer dropped (D70).
  `GET /api/robots/catalog`, `POST /api/robots/{id}/enable`; only fleet arms can run (409 otherwise).
- ✅ Any two fleet arms can be teacher and learner in Transfer Lab and Real Data. Live check: Panda → iiwa 14, layout 7:
  the iiwa could not use the Panda's far-side route (collisions), went over the wall instead, 0.81 mm, 0 contacts.
- ✅ Sign-in with Google and GitHub (D72): `/api/auth/{config,me,login,callback,logout}`, gated POST endpoints,
  `started_by` on runs; header button, sign-in dialog, buttons ask to sign in when needed. Not live until the OAuth
  apps exist (deploy/README.md).
- ✅ UI (D73): soft surfaces and motion off the landing page; page map; Robots (cards, at a glance, full passport
  behind a disclosure, Add a robot); Transfer Lab (robot pickers, two plain steps, decision detail in one section);
  Skills (plain skill names, librarian explained); Real Data and Results trimmed; new Under the hood page.
- ✅ Tests: 244 backend (new: auth, fleet), Playwright suite updated (Under the hood, add-a-robot).

## Simpler site, reliable progress on the cloud ✅ (2026-10-31)
- ✅ "Backend unreachable" on Real Data replays (live site): reproduced. The Codespaces proxy cut the progress stream
  after 100 s of silence while replays queued and ran for ~2 min each (139 s executing, mostly OSMesa rendering).
  Fixed with SSE keep-alives + polling fallback (D74) and lighter cloud video settings (D75); the page now says when a
  run is waiting its turn on the shared simulator.
- ✅ Navigation cut to six items; How it works moved under the home hero (with "Where the AI model fits").
- ✅ Try it: a three-step guided flow (pick robots → teacher learns and saves → learner learns and saves), plain
  result sentences built from the stored run, and "What just happened" telling that run's story; technical detail
  (imagination, joint limits, log) behind a disclosure.
- ✅ Robots: plain facts with one-line meanings, task counts (not saves), technical sheet behind a disclosure.
- ✅ Skills rebuilt as task cards (who can do it, how, learned itself / from whom, who can't yet), robot filter,
  librarian strip with plain suggestions.
- ✅ Results: computed verdict with an honest caveat (wall + roof layouts needed more searching), two bar comparisons,
  plain descriptions of the three approaches; full comparison and raw data behind disclosures.
- ✅ Tests: 244 backend, 17 Playwright.

## Watch runs live, see every try ✅ (2026-11-01)
- ✅ Try it, All runs and Real data show the simulation while it runs: a live MuJoCo picture (newest rendered frame)
  next to the run's stages (set up, routes checked, route order from the teacher's skill, physics tries, final
  recording), filled in as progress events arrive, plus a map of every route drawn as it is checked (D77).
- ✅ Every physics try now has its own clip and hand path; any try can be replayed from the step list (D78).
- ✅ "All runs" is in the nav. A run opens in a dialog in view (it used to open above the list, off screen), filters
  cover every run type, results filter on the server, and the list pages instead of capping at 200 (D79).
- ✅ Cloud: rendering without shadows (5× faster frames on OSMesa); registry and clips on a Docker volume so redeploys
  keep runs.
- ✅ Deployed 2026-11-03 (`020d64f`): the 9 runs already on the live site were copied onto the `nimbotics-runtime` volume;
  a discovery run on layout 77 showed live frames, recorded 3 try clips and finished in 9.4 s (was ~17 s with one clip).
- ✅ Tests: 252 backend (live frames, try clips, route events, compact list, paging), smoke, Playwright.

## Logo ✅ (2026-11-03)
- ✅ New wordmark (`frontend/components/Logo.tsx`): the leading n is drawn as a robot arm with its gripper as a dot,
  and the dot on the i is the accent color; drawn in em units so it matches IBM Plex Sans at any size. Used in the
  header and presentation mode; screen readers hear "nimbotics".
- ✅ App icon: the arm n on a dark rounded tile (`app/icon.svg`), rendered into `favicon.ico` (16/32/48) and
  `apple-icon.png` (180).

## Own domain ✅ (2026-11-03)
- ✅ `deploy/codespace.sh` starts a Cloudflare Tunnel (`cloudflare/cloudflared:2026.10.0`, host network → :7860) when
  the `CLOUDFLARE_TUNNEL_TOKEN` Codespaces secret is set; nothing changes without it (D80).
- ✅ `www.` of `NIMBOTICS_PUBLIC_URL` redirects to it (308, path and query kept); the apex, codespace link and
  localhost are served as before. Tests: `test_cloud.py` (+2).
- ✅ Live at https://nimbotics.net (2026-11-03): domain from Namecheap, nameservers moved to Cloudflare (Free plan),
  tunnel `nimbotics` with routes nimbotics.net and www.nimbotics.net → http://localhost:7860, Codespaces secrets
  `CLOUDFLARE_TUNNEL_TOKEN` and `NIMBOTICS_PUBLIC_URL`. Checked from outside: `/api/health` 200, home page 200,
  `www.nimbotics.net/robots?x=1` → 308 to `https://nimbotics.net/robots?x=1`; stored runs kept. Image built at
  `3e57264`. Sign-in is still off (no OAuth secrets), and the domain is down whenever the codespace is stopped.


## Teach page, more tasks and robots, robot upload, Muse skill scout ✅ (2026-11-03)
- ✅ Menu: "Try it" is now **Teach**, after Skills (Home, Robots, Skills, Teach, Real data, Results, All runs).
- ✅ Layout numbers are no longer asked for: each run gets a new random layout; "Repeat an exact layout (advanced)"
  explains and sets one. The learner chooses "the same layout" or "a new random layout" (D81).
- ✅ Six task types with a picker and top-view sketches; teaching runs take a task type (D81).
- ✅ Catalog: Kinova Gen3, Rethink Sawyer, Unitree Z1 (10 arms); resting-contact exclusions and unlimited ranges fixed
  (D82). Smoke: all 10 PASS.
- ✅ Upload your own robot on the Robots page (MJCF, URDF or zip with meshes), with an example arm to download; the
  example plans 5 of 6 task types, a zipped Menagerie ViperX (meshes) uploads, PiPER is refused with its sag (D83).
- ✅ Muse skill scout on the Teach page: "Describe it" → task type, skills to learn from or a teacher, one click sets
  up the steps; offline scout without a key (D84). Verified locally with a real call: "Put a cup on a high shelf" →
  shelf task, teach the Panda first; the Panda then learned it (layout 2881) and the UR5e learned it from the Panda.
- ✅ Smoother live view: buffered frames at 15 fps, played back evenly (D85).
- ✅ Tests: 314 backend (uploads 12, scout 10, live buffer 2, task types), smoke 10/10, Playwright.
- ⬜ Live site: Muse needs the `MODEL_API_KEY` Codespaces secret (deploy/README.md); until then it shows the offline
  scout.

## Muse designs new task types ✅ (2026-11-03)
- ✅ "Design a new task" on the Teach page: Muse turns a description into a new task type (layout, title, summary,
  what it leaves out), checked against fixed limits before it is saved; top and side sketches and the list of checks
  are shown; "Teach this task" selects it. Designed types are listed under the built-in ones with who designed them
  (D86). Offline designer without a key (6 templates: open box, beam, staggered walls, high shelf, staircase, wall).
- ✅ Measured: offline templates on Panda and UR5e, two layouts each: beam, staggered walls, high shelf, staircase and
  wall all learned; the open box was learned by the UR5e only (Panda and Gen3 hands hit its walls).
- ✅ Real Muse calls (local): "Reach over a low fence and into a bin behind it" → 1 call, $0.0009, learned by no arm (wrists hit the bin);
  with measured limits and learning evidence in the prompt, "Reach into a bin that sits behind a low fence" → 2 calls (Muse fixed a
  broken first layout), $0.0012; the UR5e learned it (over the fence, 8 cm clearance, 0.6 mm), the Panda did not.
- ✅ Tests: 350 backend (task design 36), smoke 10/10, Playwright 20/20.

## Landing page: How it works as a scroll story ✅ (2026-11-03)
- ✅ Below the hero, a pinned scroll-driven 3D illustration in the site theme tells the idea in four one-line beats
  (Learn, Remember, Adapt, Prove), caption centred above the scene and progress below it. The camera orbits as you
  scroll (perspective SVG, no 3D library). Arms are lit solids (pedestal and turret, tube links, joint housings, a
  two-finger gripper that closes around the start and target knobs); the glass wall is depth-sorted against the
  gripper; everything casts a floor shadow. Robot A's failed tries stop where any drawn part first touches the wall
  (spark, red flash, an X at the end of each try's own route; the gripper is the widest part, so it is what meets the wall), the task folds
  into a skill card laid out like the Skills page (task, robot row, route, "learned it itself"); as Adapt begins the card
  lifts away, its route slides out of the thumbnail and settles as the dashed "Robot A's route" in front of a
  differently built Robot B while the task rises from the floor, and B previews and traces its own route, then the physics
  checks and the new skill's lineage. Clearances were checked numerically: successful routes clear the wall by about 28 units, failed tries
  touch it, no part passes through a post or the floor. It is an illustration and shows no run data.
- ✅ Under the story: seven short questions and answers (what it does, why not joint angles, who decides, where AI
  fits, real robots, which arms, failures) and "Try it now". The old step list, glossary, evidence cards and server
  status panel are gone from the home page; the simulation-only note is the "real robot" answer and the footer. On phones the stage shrinks
  to the scene with numbered progress.
- ✅ Tests: 350 backend, smoke 10/10, Playwright home + how-it-works tests updated and passing.

## Header: neumorphic nav pill ✅ (2026-11-03)
- ✅ The logo stands on its own at the left, sized to the nav pill (32px, 26px on phones) and aligned with the page edge; the nav sits centred in a recessed pill track with a raised thumb that
  slides to the current page (`components/NavPill.tsx`); Sign in / the user chip are raised soft buttons that press in.
  The header has no bar or border, just a light blur over the page. On phones the track scrolls to the current page.
- ✅ Playwright control-center 19/19. Frontend-only change, so backend `make test` / `make smoke` were not rerun.

## Console pages: less text, more at-a-glance visuals ✅ (2026-11-03)
- ✅ Robots, Skills, Teach, Real data, Results and All runs: page intros cut to one line; explanations that were
  paragraphs moved to hover hints (`title`) or became chips. Numbers are unchanged and still come from stored runs.
- ✅ Robots: facts are big-number tiles (joints, reach, learned itself, learned from others); upload rules are chips.
- ✅ Teach: the run steps show chips (placement, joints, route checks, final checks) instead of sentences; the learner
  step shows what it does as chips and the layout choice is a toggle. Offline / Muse labels are kept.
- ✅ Real data: pick the replay robot from thumbnail cards. Results: by-layout cards show where sharing helped or
  hurt; the generated sentences fold under "What the numbers say". All runs: cards use robot names (a replay
  showed "null → panda_01") and compact stat chips.
- ✅ `make test` 350 passed, `make smoke` pass, tsc + eslint clean; Playwright passes (see Library below).

## Library: skills and runs in one place ✅ (2026-11-03)
- ✅ Nav is now Home · Robots · Teach · Library. Real data and Results pages are gone; Skills and All runs became the
  Library's two views (`components/library/`). Old links (`/skills`, `/history`, `/real`, `/evaluation`) forward
  to the Library with their query.
- ✅ Shared filters across both views: search, robot, task type and one layout, plus where a skill came from (Skills)
  or run type and result (Runs). Everything is in the URL, including the open run.
- ✅ Links both ways: a task card → "Every run on this layout"; a skill → "Open the run that made it"; a run that
  saved a skill → "Its saved skill". Run cards name their task ("Reach past a wall · layout 7") and mark saved runs.
- ✅ Backend: `GET /api/runs?family=&scene_id=` filters by task type or layout; robot / task filters apply before
  paging (robot used to filter after the limit); compact runs carry `results.scene_id`. 3 new tests.
- ✅ `make test` 353 passed, `make smoke` pass, tsc + eslint clean, Playwright control-center 17/17 (real-data and
  results tests removed with their pages; a new test walks skill → runs → run → skill).
- Note: the dev backend on :8000 started before this change and has no auto-reload, so the layout filter and task
  names on run cards show only after it restarts.

## Home · Lab · Library ✅ (2026-11-03)
- ✅ Nav has three places. Teach is renamed Lab and lives at `/lab`; the Robots page is the Library's Robots view
  (fleet cards, at-a-glance tiles, technical sheet, add / upload). Picking an arm there sets the robot filter, and
  "See its skills" / "See its runs" switch view with that robot kept.
- ✅ `/transfer`, `/robots` (and the earlier `/skills`, `/history`, `/real`, `/evaluation`) forward with their query
  through `components/Forward.tsx`. Links across the app and `docs/ARCHITECTURE.md` point at the new places.
- ✅ `make test` 353 passed, `make smoke` pass, tsc + eslint clean, Playwright control-center 17/17 (tests now
  also check that `/robots` and `/transfer` forward).

## Library · Lab · Blog, and sign-in for the Lab ✅ (2026-11-03)
- ✅ Nav is Home · Library · Lab · Blog. The account control is always top right: a "Sign in" button (with the
  Google mark when Google is set up), or the user's picture and name with a profile menu (Open the Lab, Your posts,
  Write a post, Sign out). If sign-in isn't set up on the server, the dialog says so instead of hiding the button.
- ✅ Lab: signed-out visitors get one card ("The Lab is where robots learn", Continue with Google, browse the
  Library). The Library stays open; adding or uploading robots and saving skills ask for sign-in (server-enforced).
- ✅ Blog: list (newest first, featured first card), read, write with a preview, edit and delete your own posts.
  `backend/app/api/blog.py`, `models/blog.py`, `blog_posts` table; 9 backend tests.
- ✅ Checked in the browser against a temporary backend with placeholder Google settings: gate, the Google redirect
  (`accounts.google.com`, scope openid email profile, back to `/lab`), a signed-in test user writing a post,
  markup shown as text, profile menu, sign-out bringing the gate back, phone width.
- ✅ `make test` 362 passed, `make smoke` pass, tsc + eslint clean, Playwright 19/19 (new: sign-in placement and the
  "not switched on" dialog, and a blog write → edit → delete flow).
- ⬜ Real Google sign-in needs `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and `NIMBOTICS_SESSION_SECRET` on the
  server, and the redirect URI `https://nimbotics.net/api/auth/callback/google` registered with Google
  (deploy/README.md, "Turning on sign-in"). Not set locally, so the Lab is open in local dev.

## Header: no Home item, bigger nav, black sign-in ✅ (2026-11-03)
- ✅ Nav is Library · Lab · Blog (the logo is the way home). Nav links are 44 px tall (track 56 px); the sign-in
  button is solid ink, 56 px, with the Google mark on a white disc; the signed-in chip matches its height.
- ✅ Measured at 1440 px: nav track and button both span y 16–72 (centre 44); the logo's letters measure 29.6–58.5
  (centre 44); logo left and button right sit on the page gutter (32 px). At 375 px logo and button share the top
  row on one centre line with 16 px gutters, nav centred below, no horizontal scroll.
- ✅ Restarted the dev backend on :8000 (nothing was running) so the blog API and run filters are live.
- ✅ `make test` 362 passed, `make smoke` pass, tsc + eslint clean, Playwright 19/19.

## Sign-in: why it didn't work, and the local fixes ✅ / ⬜ (2026-11-03)
- Cause: no Google client is configured anywhere (`/api/auth/config` shows no providers locally and on
  nimbotics.net), so the Sign in button could only say sign-in is off.
- ✅ Fixed two local-dev bugs that would have broken it even with keys: after Google, people were sent to the API
  origin (`:8000/lab`, a 404 in dev); now `NIMBOTICS_APP_URL` sends them to the pages (`:3000`). And the pages on
  `localhost:3000` called the API on `127.0.0.1:8000`, a different site, so the Lax session cookie was never sent;
  the default API base is now `http://localhost:8000`. Checked in the browser with a temporary user (removed).
- ✅ Local `.env` now has a generated `NIMBOTICS_SESSION_SECRET`, `NIMBOTICS_APP_URL` and empty Google fields.
- ⬜ Needs the owner: a Google OAuth client (redirect URIs `http://localhost:8000/api/auth/callback/google` and
  `https://nimbotics.net/api/auth/callback/google`), its id and secret in `.env` locally and as Codespaces secrets
  for nimbotics.net, then a backend / container restart (deploy/README.md, "Turning on sign-in").

## Google sign-in client created ✅ / ⬜ (2026-11-04)
- ✅ Google Cloud project `nimbotics` (account azeineld1@gmail.com): consent screen "Nimbotics", External, authorized
  domain nimbotics.net, home page https://nimbotics.net, privacy policy https://nimbotics.net/privacy; web client
  "Nimbotics web" with redirect URIs `https://nimbotics.net/api/auth/callback/google` and
  `http://localhost:8000/api/auth/callback/google`; published "In production" (basic scopes, no logo: no review).
- ✅ `/privacy` page added (linked from the footer), written from what the backend stores.
- ⬜ The client id and secret go into `.env` (local) and Codespaces secrets (nimbotics.net) by the owner; then restart.

## Sign in with email or Google ✅ (2026-11-04)
- ✅ Header shows a plain black "Sign in" (no Google mark) that opens `/signin`; pages `/signin` ("Sign in to
  Nimbotics": Google, or, email → password) and `/signup` ("Create your account": Google, or, email + password with a
  show/hide eye → your name) follow the owner's reference layout, with no site nav. The Lab gate offers Sign in and
  Create an account; both come back to where you were.
- ✅ Backend: `POST /api/auth/register`, `POST /api/auth/signin` (`api/password_auth.py`, `services/auth/passwords.py`,
  `credentials` table); 16 tests (hashing, one account per email, validation, one failure message, lockout, sign-up
  cap). Tests and Playwright now blank the session secret and Google keys so a filled-in `.env` can't leak in.
- ✅ Checked in the browser on localhost with a generated test account (deleted after): sign up → back to the Library
  signed in; sign out; wrong password → "Wrong email or password."; right password → back to the Lab; phone width.
- ✅ `make test` 379 passed, `make smoke` pass, tsc + eslint clean, Playwright 19/19. Privacy page covers email accounts.
- ⬜ No email verification or password reset yet (need an email sender). nimbotics.net still needs the Codespaces
  secrets and a deploy.

## Deployed to nimbotics.net ✅ (2026-11-04)
- ✅ Codespaces secrets: GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET (copied from the local `.env` without printing them)
  and a fresh fixed NIMBOTICS_SESSION_SECRET. Codespace restarted, `cddfbf8` pulled, image rebuilt, container swapped.
- ✅ Live: `/api/auth/config` shows Google + email accounts on; `/`, `/library`, `/lab`, `/blog`, `/signin`, `/signup`,
  `/privacy` and the old `/transfer`, `/robots` links answer 200; Google login returns to
  `https://nimbotics.net/api/auth/callback/google` and Google accepts the client.
- ⬜ A first real sign-in on the live site is the owner's to try.

## Library as a shared registry ✅ (2026-11-04)
- ✅ Library header is just the title and "Open the Lab"; one search bar sits under it. Typing searches the view;
  matching robots and task types are offered and become removable tokens. Fixed choices are chips (known by several
  robots / one, sort, run result, run type); no dropdowns.
- ✅ Skill cards: task from above plus teacher → learners (two names, then +N). A skill page lists who worked it out and
  who learned it from whom (collapsed after 6), "Not yet" robots (collapsed after 8) with a Teach link each, and links to
  every run on the layout. Robot pages show the arm, its counts, a paged grid of what it knows and the technical sheet.
- ✅ Past 12 skills, browsing shows one sideways row per task type (6 at a time); search or a task token shows a
  paged grid (24). Robots page 24 at a time; adding a robot sits behind one button.
- ✅ Removed: the librarian's "What to teach next" strip (backend API kept), the site footer's simulation sentence
  (footer keeps How it works · Privacy). Old `/robots?robot=` links open that robot's page.
- ✅ Fixed a race where removing a filter and typing straight after brought the filter back.
- ✅ Checked in the browser with real data, at phone width (no sideways scroll), and with the lists inflated 40× in the
  page only (160 skills, 43 robots) to see rows, paging and collapsing. `make test` 379 passed, `make smoke` pass,
  tsc + eslint clean, Playwright 19/19.

## Library: lists, no Runs tab ✅ (2026-11-04)
- ✅ Skills tab is a plain list (title, who taught whom, robot count); sections by task type once there are 13+.
  Robot cards keep their pictures.
- ✅ Runs tab removed. Runs now sit on the skill page (runs on that layout) and robot page (recent runs), collapsed to
  5 each. `/history` and old `?layout=` links still land somewhere sensible.
- ✅ Skill page: picture and robot list on the left, the picked robot's video/stats/lineage and the runs on the right.
  Robot page: facts, skills it knows, recent runs, technical sheet. Kept the Lab session's "Open it in the Lab" and
  "Teach the X" links.
- ✅ tsc + eslint clean; Playwright 19/19 together with the Lab session's rewritten Lab tests.

## Lab: librarian-first workflow and redesign ✅ (2026-11-04)
- ✅ The Lab is rebuilt in the Library's style: title, robot avatars as chips, one describe bar, task-type chips,
  one card that says what the library holds, and the run below it. Old four-step teacher/learner flow removed.
- ✅ Librarian check first (`POST /api/library/check`): replay a known skill (no retraining), adapt another robot's
  skill to this robot (best body match, saved when verified), or learn directly when nobody knows it (saved when
  verified). A requested source robot without the skill is explained and direct learning offered.
- ✅ "Improve this skill" adapts another robot's experience onto the same layout and keeps it only if it is verified,
  safe and measurably faster or shorter; the verdict and the measured comparison are stored on the run and shown.
- ✅ Task matching asks before creating: confident / unsure / none with alternatives and a question; designing a new
  task is the last option; near-identical designed layouts reuse the existing type.
- ✅ `make test` 391 passed (new: `test_learning_check.py`, `test_learning_api.py` with real MuJoCo runs of learn →
  adapt → improve), `make smoke` pass, tsc + eslint clean. Checked in the browser on a copy of the dev registry:
  replay, improve (kept, 2.82 s vs 2.82 s), adapt (UR5e onto a shelf, saved, card turned to "known"), learn (Panda
  between two posts, saved), Muse's unsure match, phone width without sideways scroll.

- 🐞 Live Muse scout answers were always cut off: reasoning tokens count toward `max_tokens`, and the shared 1200
  left ~130 for the JSON (finish_reason `length`), so every call fell back to the offline scout ("answer is not
  JSON" / "empty answer"). The scout now has its own `SCOUT_MAX_TOKENS = 4000` (like the designer) and logs each
  fallback. Checked with one real call: Muse answered (1240 reasoning tokens), match "none". When nothing fits,
  "Design a new task for this" is now the primary button (still a user click, never automatic).

## Cloud Library, phase 1: Postgres + R2 storage ✅ (2026-11-04)
- ✅ `DATABASE_URL` puts the registry on Postgres (psycopg 3, pre-ping for Neon); SQLite stays the local default.
- ✅ `NIMBOTICS_S3_*` file store (`services/storage.py`, R2 or any S3 bucket): run folders pushed after each run,
  snapshots after each passport, uploaded robots before they are recorded (store down → 503, nothing added) and
  pulled back at startup. `/artifacts` serves the disk copy, else redirects to the bucket.
- ✅ `scripts/copy_to_cloud.py` (rows + files, re-runnable), `scripts/make_bucket.py [--check]`,
  `deploy/cloud-dev.compose.yml` (Postgres 17 + moto S3 server), `backend-cloud-dev` launch config on :8010.
- ✅ Checked locally: the dev Library (45 runs, 13 skills, 1 uploaded arm, 256 files) copied into Postgres + the S3
  stand-in; an API started with an empty disk listed the same counts, fetched the uploaded arm, redirected an old
  run video to the bucket (same 39 232 bytes) and pushed a new motion check's `motion.mp4` + `final.png`.
- ✅ `make test` 411 passed (new `test_cloud_storage.py`: moto S3, /artifacts fallback, upload survives a lost disk,
  store-down upload refused, copy re-run; the Postgres case ran against Docker Postgres), `make smoke` pass.
- ✅ Real Neon + R2 in use on nimbotics.net since 2026-11-04 (see "Cloud Library live" below).

## Cloud Library, phase 2: private workspaces ✅ (2026-11-04)
- ✅ Owner + visibility on runs, skills and uploaded robots (DECISIONS D101). New signed-in work starts private; old and
  signed-out work stays public; existing databases gain the columns at startup.
- ✅ Every read is filtered by viewer: run/skill/robot lists and pages, live frames, event streams, transfers, improve,
  library check and scout; shared reports, the demo story and the task designer use public work only. `/artifacts`
  enforces the same rule and marks private files uncacheable; private bucket files get signed links only.
- ✅ `POST /api/visibility` with dependency plans (409 + list until confirmed; refuses changes that would break
  someone else's work). Library: "Everyone / Mine" chips (`?who=mine`), Private markers on skills, robots and runs,
  a visibility control on skill, robot and run pages, and the Lab says when a saved skill is private.
- ✅ `make test` 423 passed (new `test_sharing.py`: two accounts, private runs/skills/robots/files, publish with
  dependencies, refusals, sign-in off, old schema upgrade), `make smoke` pass, tsc + eslint clean. Checked in the
  browser on a copy of the dev registry: Ada's new skill showed only under Mine with a Private marker, its video
  played for her and was 404 for a signed-out visitor; "Make this skill public" listed its run, and after confirming
  the skill, run and video were public. Phone width: no sideways scroll.
- ⬜ Not run: Playwright e2e. Phases 3–4 (catalog arms in the store, more robot kinds).

## Cloud Library, phase 3: catalog arms in the file store ✅ (2026-11-04)
- ✅ `services/model_store.py`: each catalog arm stored under its Menagerie commit with a hash manifest; a server
  without the files fetches and hash-checks them (fleet arms at startup, others when added). DECISIONS D97.
- ✅ `copy_to_cloud.py` uploads the ten catalog arms (358 files); re-runs skip stored hashes. Fixed two copy bugs found
  on the way: a source or a target from before the phase-2 columns.
- ✅ Checked locally against Postgres + the S3 stand-in: an API started with an empty models folder fetched the Panda
  and UR5e at startup, and adding the Lite 6 fetched it on demand; all three hashes equal the local checkout.
- ✅ `make test` 429 passed (new `test_model_store.py`, two copy cases), `make smoke` pass.

## Cloud Library, phase 4: more robot kinds in uploads ✅ (2026-11-04)
- ✅ Any robot that carries an arm: limbs of 3–10 joints are offered (409 + list when there are several), the rest is
  held still (joints and what drives them removed, a floating base fixed at its home pose), every change listed in the
  report. Tasks and the motion check are placed in front of the arm's mount (`services/hold_still.py`, D98).
- ✅ Model-only uploads: any robot stored with a picture under "Stored models", private until shared, never run.
- ✅ Upload page: an arm picker and "keep it as a model only"; pages measure "in front" from the mount
  (`lib/placement.ts`).
- ✅ Real Menagerie robots at the pinned commit: ALOHA, Unitree G1, Unitree Go2 (model only) and TidyBot uploaded;
  G1 and TidyBot pass the motion check (0.6 mm, 0.2 mm). Wall reach layout 42 failed on G1, ALOHA and TidyBot with
  recorded physics reasons (self-contact, the held second arm, wall clearance).
- ✅ `make test` 434 passed (new `test_robot_kinds.py`), `make smoke` pass, tsc + eslint clean. Browser check on a copy
  of the dev registry: the ALOHA upload offered both arms and joined the fleet as private; the Go2 kept as a model only
  showed under Stored models, hidden from signed-out visitors until made public. Phone width: no sideways scroll.
- ⬜ Not done: rotated boxes for mounts that are not quarter turns (headings are rounded, and the placement says so);
  a whole-robot view in snapshots of uploaded arms (they use the arm camera).
- ✅ Library filters calmed (D99): the row of black chips (Everyone/Mine, Known by, Sort) became a quiet
  "All · My library" toggle (signed in), one Filters panel (known by, robot, task type, clear; a count badge when any
  is on) and a Sort menu. A "known by" choice now also shows as a removable token in the search bar. Checked in the
  browser at 1280 px and 375 px (panels open over the list, no sideways scroll, Escape returns focus).

## Lab and Library polish ✅ (2026-11-04)
- ✅ Lab decluttered (D96): robot and teacher are dropdowns (search from 7 robots), the decision card is task →
  one-line headline → stored metrics → one primary button, and the run shows the video beside a progress/result panel
  (result compared with the teacher's or old skill, final checks) instead of a 3D route picture. The 3D route view
  was dropped after review; designed tasks keep a 3D layout preview. Checked live (Capsule arm adapting the UR5e's
  shelf skill: 1.79 s vs 2.36 s, saved), at phone width; e2e 20/20.
- ✅ Library filters calmed (D99): the row of black chips (Everyone/Mine, Known by, Sort) became a quiet
  "All · My library" toggle (signed in), one Filters panel (known by, robot, task type, clear; a count badge when any
  is on) and a Sort menu. A "known by" choice now also shows as a removable token in the search bar. Checked in the
  browser at 1280 px and 375 px (panels open over the list, no sideways scroll, Escape returns focus).
- ✅ Faster, cleaner task matching: the scout uses minimal reasoning (5–9 s instead of 11–21 s on the live API,
  same answers after a layout-matching hint in the prompt). The suggestion card is one line with "Use this task", the
  alternatives, Muse's question with an answer box ("Search again"), and "Design a new task" last; the model name is
  no longer shown (offline answers still say "offline"). Example chips search straight away.

## Cloud Library live, no duplicate sharing, "Shared by" ✅ (2026-11-04)
- ✅ nimbotics.net runs on Neon Postgres + private R2 (checked from inside the container: postgresql, store configured).
  Copied: 32 runs, 7 skills, 5 passports, 105 files, 10 catalog arms; real R2 passed write/list/read/delete.
- 🐞 A local `.env` holding the production DATABASE_URL (pasted from Neon's "Copy .env") let a local `make transfer`
  write 2 runs + 2 skills (no videos) into production, and a local dev backend connect to it. Removed the lines and
  restarted the local backend on SQLite; the 2 stray runs remain for the user to delete (SQL given).
- ✅ Public sharing refuses duplicates (same robot + layout unless measurably better; the same robot model) and records
  who shared what (D102). `make test` 437 passed, `make smoke` pass, tsc + eslint clean; browser check: a robot made
  public shows "Shared by you" to its owner and "Shared by Ada" to signed-out visitors.

## Always-on server scripts ✅ (2026-11-04)
- ✅ The codespace used all 120 free core-hours (on since 2026-10-31); staying on it would cost ~$0.36 an hour. Added
  `deploy/vps.sh` (server side) and `deploy/move_to_vps.sh prepare|cutover|update` (from your computer) to run the same
  image on an amd64 server behind the same Cloudflare Tunnel (D103, deploy/README.md "Always-on server").
- ✅ Checked against the live codespace: the settings reader returns exactly the 11 settings the site uses plus the
  tunnel token (names and lengths only were shown); it first returned the 2 unset ones with their own names as values,
  now skipped.
- ✅ Live on Hetzner (2026-11-05): CX23 `nimbotics` (2 vCPU, 4 GB + 4 GB swap, 40 GB, Nuremberg, $7.09 a month);
  CX33–CX53 were out of stock in every EU location. The codespace had been stopped by GitHub for billing (site down,
  Cloudflare 530), so its settings could not be copied: they came from the local `.env`, Neon, Cloudflare (same
  tunnel token) and a new R2 token `nimbotics-server`; a new session secret signs everyone out once. Image built on
  the server (14 GB disk used after cache cleanup). Checked: /api/health 200, www → 308, 36 runs and 11 skills from
  Neon, R2 read and write in the logs, URSim 5.26 ready.
- ⬜ API calls take ~1.1–1.4 s: the server is in Germany and Neon is in US East, so every query crosses the Atlantic.
  A Neon project in Frankfurt (copied with `scripts/copy_to_cloud.py`) would fix it.
- ✅ Deleted the stopped codespace `agentnet-demo` (2026-11-22).
- ⬜ Delete the old R2 token `nimbotics-site`.

## Library / engine split, slice 1: server modes and `nimbotics-engine` ✅ (2026-11-04, branch only, not deployed)
Plan in DECISIONS.md D104. Nothing ships before the hackathon ends on 2026-11-10; the live site stays in `full` mode.
- ✅ `NIMBOTICS_MODE` = `full` (default, unchanged) | `library` | `engine` (`app/modes.py`); unknown values fail at start.
- ✅ `library` mode starts no simulation worker and computes no passports; every endpoint that queues a run answers
  501 with a pointer to the engine. Robots, skills and runs are still served from the registry.
- ✅ `nimbotics-engine` (`app/engine_cli.py`): binds 127.0.0.1 only (default :7860), keeps its SQLite and files under
  `~/.nimbotics` (or `--home`), and blanks the hosted database, bucket and sign-in settings even if `.env` has them.
  CORS allows localhost plus `NIMBOTICS_SITE_ORIGIN` (default https://nimbotics.net) and answers Chrome's
  private-network preflight (Starlette's `allow_private_network`, engine mode only).
- ✅ `/api/health` reports `mode` and `capabilities.simulate`, so the site can find a running engine.
- ✅ Checked live: engine started from a fresh folder, answered the site's preflight with allow-origin and
  allow-private-network, listened on 127.0.0.1 only, and ran a Panda motion check to completion.
- ✅ `make test`: 447 passed, 1 skipped (11 new in `tests/test_modes.py`). `make smoke`: all robots PASS.
- ✅ Slice 2 done below.

## Library / engine split, slice 2: the Lab runs on the engine 🟡 (2026-11-04, branch only, not deployed)
Plan in DECISIONS.md D105.
- ✅ `lib/workspacePick.ts` decides where the Lab runs from the site's and the engine's `/api/health`: the site when
  it simulates (or predates the split), else an engine on a loopback address, else none. 6 unit tests
  (`npm test`, Node's own runner, no new dependency).
- ✅ `lib/backend.tsx`: a context for the backend a part of the page uses (default: the site), read by `useApi`,
  `useRunStream`, `useLiveFrame` and the new `useApiUrl`; the API helpers that start work take an optional base.
- ✅ The Lab: with no engine it shows the start steps and keeps looking every 4 s; once the engine answers it switches
  without a reload, shows "on your computer", needs no site sign-in, and
  says "Saved on this computer" instead of "Saved to the Library". New `/engine` page.
- ✅ Checked in the browser against a `library`-mode site (:8002, copy of the demo registry) and an engine (:7860):
  start steps shown → engine started → Lab switched by itself → scout matched "Reach under a low beam" to
  `wall_roof_v1` → the UR5e learned it on the engine (near side, 12 cm clear, 0.8 mm off target, 0 contacts),
  with snapshot, tries and video all served by the engine. The Library page kept reading the site.
- ⬜ The Lab's librarian check sees only the engine's own skills until slice 3 pulls public skills from the Library.

## Library / engine split, slice 2b: everything else that simulates ✅ (2026-11-05, branch only, not deployed)
Plan in DECISIONS.md D106. Correction to the first slice 2 note: `/robots`, `/transfer`, `/real` and `/evaluation` are only
redirects into the Library and the Lab. What really started work outside the Lab is below.
- ✅ Adding a catalog arm or uploading a robot in the Library goes to the engine on a `library` site, and says the robot
  is on your computer, with a link to the Lab. The Lab's "+ Add a robot" is back.
- ✅ A robot page's motion check starts from "Run on my computer" on a `library` site. `/present` Run live runs on the engine.
- ✅ Fixed: slice 2 contacted the engine on every Lab visit, even on a site that simulates, which could show visitors a
  browser permission prompt. The engine is now contacted only when the site cannot simulate and the visitor asked for
  work. Browsing the Library and opening `/present` never contact it (tested on both kinds of site).
- ✅ `make engine` starts the engine without needing the editable install. On this Mac `.pth` files in the venv carry the
  macOS `hidden` flag and Python 3.13 skips them, so the `nimbotics-engine` script fails with "No module named 'app'".
- ✅ `make e2e-split`: 9 browser tests on a `library` site with sign-in on, a real engine and the website.
- ✅ `make e2e` 21 passed. `make test` 448 passed, 1 skipped. `make smoke` all PASS. `npm test` 6 passed. Lint clean.
- ⬜ A motion check for a robot the engine lacks gets the engine's 404/409 message; slice 3 brings Library robots over.
- ⬜ Safari's handling of http://localhost from an https page is untested.
- ⬜ `POST /api/benchmarks` and `POST /api/real-data/replays` have no button in the website, so nothing moved for them.

## Link previews for X and other sites ✅ (2026-11-05, live)
- ✅ Open Graph and X card tags in `app/layout.tsx`, with `app/opengraph-image.png` (1200x630, 219 KB) captured from the
  real landing hero by `scripts/og-image.mjs`. The arm in it is the site's decorative illustration, not simulation evidence.
- ✅ Checked on the static export production uses: tags are in the `<head>` of `/` and `/engine`, and the image returns
  200 `image/png` through `mount_web` with a Twitterbot user agent. `npm test` 6 passed, lint clean, `make smoke` all PASS.
- 🟡 `make test` could not be run clean: another session's uncommitted backend work was in this checkout. Without
  `tests/test_library_link.py`: 428 passed, 20 failed, 19 of them `read_body` undefined in that session's `api/robots.py`.
  The four failing test files pass on a clean copy of the last commit (53 passed, 1 skipped). This change has no backend code.
- ✅ Deployed on request ahead of 2026-11-10, the card only: local branch `deploy/preview-card` (`84f6b28`) is the commit the
  site ran (`5700a1e`, 0 files different on the server) plus these 4 files, so the split did not ship (`/engine` is still 404).
  Live checks: Twitterbot, facebookexternalhit and LinkedInBot get the tags; the image is byte-identical to the repo's;
  `/api/health`, `/api/skills` and `/lab` return 200, `www` 308. Old image kept as `nimbotics-cloud:rollback-5700a1e`.
- ✅ The card shows in iMessage. It did not show on X, which led to two fixes, deployed as `eb9fe24` on `deploy/preview-card`
  (full backend suite on that commit: 445 passed, 1 skipped): `/robots.txt` was the export's data for the `/robots` page, now
  a real robots file, and pages answered HEAD with 405, now 200. Whether these were the cause of X's missing card is unproven.
- ✅ Purged the single URL `/robots.txt` from Cloudflare's cache; the public file is now the new 23-byte one.
- ⬜ Not yet seen on X. X may also remember the plain address, so test with a fresh one such as `https://nimbotics.net/?card=2`.

## Library / engine split, slice 3: the engine and the Library talk ✅ (2026-11-05, branch only, not deployed)
Plan in DECISIONS.md D107.
- ✅ Personal tokens: 32 random bytes, only the SHA-256 stored, shown once, 10 per person, revocable on `/engine`.
  "Connect to my account" in the Lab hands one to the engine in one click; it sits in a 0600 file and no endpoint returns it.
- ✅ Pull: opening the Lab on an engine copies public skills and their runs. Run links become Library addresses, so no videos
  are downloaded. Catalog arms join the fleet with passports computed on this computer. Reported, not copied: skills on
  uploaded robots, task types this engine lacks, and skills from a different model of an arm.
- ✅ Share: "Share to the Library" sends one zip, ancestors first. The Library checks the run and skill (succeeded, verified,
  zero collisions, its own tolerance, agreeing with each other), the robot (catalog arm, in its fleet, same model hash),
  ancestors, links, file type by name and first bytes (.mp4, .png), paths, sizes and a daily limit. It sets owner,
  `started_by`, `computed_on` and private itself, whatever the zip says.
- ✅ Everything from an engine shows "Simulation-verified on the publisher's computer · not re-run by Nimbotics", and such a
  skill can never displace a public skill the Library computed.
- ✅ Engine protection now that it holds a credential: Host must be localhost (DNS rebinding), other websites' state-changing
  requests get 403, and the Library address must be https or on this computer.
- ✅ `make test` 511 passed, 1 skipped (63 in the new `tests/test_library_link.py`, on real simulation runs). `make e2e` 21 passed.
  `make e2e-split` 12 passed: real `library` site with sign-in on, real engine, real browser, from connect to public.
  `make smoke` all PASS. `npm test` 7 passed. Lint clean.
- ✅ Fixed along the way: the e2e seed once ran without its blanked settings because `A=1 cmd1 && cmd2` covers only cmd1. It wrote
  one run and skill to the local dev registry (not cloud: `.env` has no cloud settings). Those were removed by exact id; the
  seed now uses `export`, and the dev registry was checked unchanged afterwards.
- ⬜ Add every catalog arm to the Library's fleet once, in `full` mode, before switching the site to `library` mode: a
  `library` site cannot compute passports, so it refuses skills on arms it does not list.
- ⬜ Disconnect in the Lab makes this computer forget its token; the token stays valid on the Library until it is revoked on
  `/engine`. The secret is gone from this computer either way.
- ⬜ Slice 4: uploaded robots between engine and Library (needs a safety review of
  loading strangers' model files), designed task types, optional URSim, packaging, and moving the Library to a free host.
- ⬜ Safari's handling of http://localhost from an https page is untested.

## Library / engine split, slice 4a: the verifier ✅ (2026-11-05, branch only, not deployed)
Plan in DECISIONS.md D108.
- ✅ `make verify` (`app/verifier_cli.py`) reads public skills from engines with no verdict, re-runs each on the worker thread and
  posts a verdict with `NIMBOTICS_VERIFIER_KEY`. Ordinary personal tokens cannot post. It reads only public data and stores nothing.
- ✅ It trusts only a skill's robot, layout seed and route choice. Layout, placement and waypoints are regenerated and must match; IK
  is solved again; physics runs; endpoint error, clearance, time, path length and traced path are compared with what was measured.
- ✅ Verified: "✓ Simulation-verified by Nimbotics · re-run <date>", and the skill may compete under the improve rule. Refuted: skill and
  run leave the public Library at once, the owner sees which claim failed, and it cannot go public again. Inconclusive: nothing posted.
- ✅ A pull refreshes verdicts on its copies and removes copies the Library no longer offers publicly; this computer's own work stays.
- ✅ False accusations measured, since a wrong refutation hides honest work: 83 honest skills (10 arms x 6 task types x 2 layouts; 37 other
  tries found no route) all verified on the ARM machine that made them, and all 83 verified on x86 Linux in an emulated container, after
  fixing an exact layout comparison that falsely refuted 74 of them there. Not yet checked on native x86 hardware or on Windows.
- ✅ Fixed from slice 3: `family_of` reads an unknown task type as the basic wall, so pull's check could never fire. Pull and import now use
  `known_scene`, and import refuses task types the Library lacks.
- ✅ `make test` 568 passed, 1 skipped. `make e2e` 21 passed. `make e2e-split` 13 passed, running the real verifier on an honest skill and
  on one forged by a sender that is not our engine. `make smoke` all PASS. `npm test` 7 passed. Lint clean.
- ⬜ It does not check search effort (`candidate_outcomes`) or whether a run's video shows the same motion.
- ⬜ Nothing schedules `make verify` yet: choose where it runs and set the key on the site, when the site moves to `library` mode.

## Engine installer, part 1: pinned models an engine can download itself ✅ (2026-11-07, branch only, not deployed)
Plan in DECISIONS.md D109 (build steps B2 to B6 of the installer audit). Nothing is pushed, released or deployed.
- ✅ Baseline: scipy removed (nothing imports it), pytest pinned below 9.2, `backend/uv.lock` refreshed (it lacked psycopg and boto3;
  scipy gone, pytest 9.1.1). Package data: the wheel now carries `app/data/real/droid_100.json` and `app/model_manifest.json` and
  nothing else from `app/data` (checked on a wheel built from a clean export: 114 entries, no conflict copies, no scipy).
  Text reads and writes in `app/` name utf-8 (a test walks the source).
- ✅ The pin lives in `app/menagerie_pin.py`; the model hash in `services/model_hash.py` with no MuJoCo import. Same value, Windows-proof
  form; `tests/pinned_models.py` pins all 10 arms' hashes, and they equal what this checkout gave before the change.
- ✅ `app/model_manifest.json` (10 arms, 358 files, 237,327,168 bytes) from `scripts/gen_model_manifest.py`, which refuses a checkout at
  another commit, a stray or missing file, or bytes that differ from git's record. Tests keep it equal to the generator's output and
  to the pins in `config` and `fetch_models.sh`.
- ✅ `services/model_fetch.py`: per-file download, checks, retries, disk check, lock, staging sweep, repair of engine-managed folders,
  `NIMBOTICS_MODEL_BASE` mirror. Tested against a local HTTP server: wrong byte, short and long files, oversized answer, dropped
  connection, 429/500/503 then success, 404, no network, full disk before and during, SIGKILL mid-download (folder absent, leftover
  swept), stray files and damaged files repaired, a user-chosen folder left alone.
- ✅ Only engine mode fetches; full and library modes never try (tested). `/api/robots/{id}/enable` and `/api/link/pull` fetch on a
  thread pool, then compute the passport on the worker: tested with an engine whose model folder starts empty and a local server
  serving the real checkout (lite6 passport hash equals the pinned value; the download ran off the worker thread).
- ✅ An arm with no scene file is skipped at startup; an unreadable stored passport counts as missing.
- ✅ `make test` 657 passed, 1 skipped (also 657 passed in a fresh venv installed from the refreshed lock, with no scipy and
  pytest 9.1.1). `make smoke` all 10 arms PASS.
- ⬜ Not yet used by anything a person runs: `engine_cli` does not set `<home>/models/<commit>` or pre-fetch the default arms (next
  step), so an installed engine still has no models until that lands.
- ⬜ Never run against real raw.githubusercontent.com in this step (the audit fetched all 358 files from it at this commit); never run
  on Windows; the Windows hash form is simulated with PureWindowsPath only. A hosted passport's hash has not been compared with the table.

## Engine installer, part 2: how the engine starts ✅ (2026-11-07, branch only, not deployed)
Plan in DECISIONS.md D110 (build steps B7 to B9 of the installer audit). Nothing is pushed, released or deployed.
- ✅ `app/engine_gl.py`: OpenGL chosen in a `python -I` child before MuJoCo loads (macOS cgl; Windows glfw; Linux egl, glfw with a
  display, osmesa). Tested with fake probes (order, fallback, a user-set `MUJOCO_GL` tried alone and named, Debian/Ubuntu and Fedora
  commands, software renderer turns effects off) and with the real probe on this Mac (cgl, "Apple M4 Max"; osmesa refused with a
  readable reason; glfw on a worker thread crashes with signal 5, which the probe reports instead of dying).
- ✅ `RenderUnavailable` (render.py): a run that cannot record fails with "Run stopped: the video could not be recorded on this
  computer" and a readable error, no skill. `lib/runOutcome.ts` stops the Lab blaming physics for crashes, render failures and runs cut
  off by a stopped engine (node tests).
- ✅ `engine_cli.py` rewritten: port 17860, home at mode 700, `<home>/.env`, held port ("already running" exit 0, other programs named),
  one engine per home (lock), models default to `<home>/models/<commit>` and the default arms are fetched before serving, newer data
  refused, ready line only after the port answers, 3 s graceful stop, `--check`, `--version`, a short message plus the log path for
  expected failures. Real processes in tests: start, health, `/`, second start says already running, same home on another port refused,
  Ctrl+C exits in under 10 s with no traceback; no OpenGL gives the fix and no traceback; an unreachable model source gives a plain
  message and leaves no folder; `--check` loads and draws Panda (pinned hash).
- ✅ Startup repair: a real kill -9 during a discover run, then a restart: the run reads failed, "The engine stopped before this run
  finished", with finished_at. Ctrl+C with an open event stream: exit 0 in 0.3 s.
- ✅ `/api/health` has `engine {version, api}` and `capabilities.render`; SQLite `PRAGMA user_version` 1 (newer refused, file left
  unchanged); `URL.create` for SQLite (folders `c%41d`, `e?f`, `a#b`, `x%2Fy`, `Jane Doé` land exactly there; the old string form
  failed on `%` and wrote `e?f` to `e`); a small page at `/` on an engine; `<home>/logs/engine.log` rotating, with tokens and keys blanked
  (tested with a real connect through the engine's API).
- ✅ `make engine`, `test_make_engine_command` and `playwright.split.config.ts` name the checkout's model folder.
- ✅ `make test` 717 passed, 1 skipped; `make smoke` all 10 arms PASS; `make e2e-split` 13 passed (the split engine's home got no
  models folder, so nothing was downloaded); `npm test` 10 passed; `tsc --noEmit` clean. `make e2e` (the full-site suite, whose
  control-center spec now watches port 17860) was not run.
- ⬜ Not run: Linux (Docker), Windows, a clean Mac, real raw.githubusercontent.com downloads from the CLI, the installer itself (next
  steps). A long run in progress at Ctrl+C may still hold shutdown while the worker finishes its current job (not measured).

## Engine installer, part 3: install scripts and a local release ✅ (2026-11-07, branch only, nothing published)
Plan in DECISIONS.md D111 (build steps B10 to B12). Nothing is pushed, released, uploaded or linked; the Windows scripts are linked
from nowhere.
- ✅ `installer/install.sh.in`, `uninstall.sh`, `install.ps1.in`, `uninstall.ps1`, `build_release.sh`, `check_release.py`;
  `make release-local OUT=<new folder outside the repo>` and `make installer-test` (129 tests: fake uv and Python, real dash and sh,
  a real flock for the engine-lock probe, a real SIGHUP mid-install; downloads nothing).
- ✅ Release built from `git archive HEAD` in a scratch clone (the working tree committed there, never pushed): `check_release.py`
  passed in release mode (curl `=https`, github.com addresses, 119 wheel entries, `app/data` only `real/droid_100.json`, manifest
  present). Two builds gave the same wheel hash. Conflict copies planted untracked in that clone (`app/engine_cli 2.py`,
  `app/services 2/`) did not reach the HEAD build; a `--worktree` build of the same clone shipped them and the check refused it.
  `make release-local ARGS="--worktree --test-render"` from this checkout passed in test mode; the same folder fails release mode
  with six reasons (file://, `=https,file`).
- ✅ Truncation (T5, first part): every cut-short copy of the release's install.sh (14,038) and uninstall.sh (4,728) run by macOS
  sh (bash 3.2), dash, bash, zsh, ksh, Debian bookworm dash 0.5.12 and bash, and Alpine BusyBox 1.36.1 ash did nothing (no command,
  no file); the whole script acted in every shell. The same harness on an unwrapped control script: 108 of 138 copies acted.
  shellcheck 0.10 clean (sh and dash) on the rendered scripts, build_release.sh and the harness.
- ✅ PowerShell (T11): `installer/tests/ps_check.ps1` in pwsh 7.4.7 on Debian (amd64 under emulation): both scripts parse with no
  errors, are ASCII, have one top-level `try`; helpers pass (argument passing, environment clear and restore, home refusals,
  launcher, old-copy and temp-folder removal, uninstall on a fake home); no cut-short copy (14,113 and 5,614) ran anything. **This
  proves parsing only.** Nothing about Windows PowerShell 5.1, Windows paths, Defender, SmartScreen, the VC++ runtime check or
  whether the engine installs and runs on Windows has been run.
- ✅ One real install on this Mac from the test render (not the clean-install matrix): `env -i`, a home folder with a space, a hostile
  `uv.toml` and `.python-version` in the current folder, `UV_DEFAULT_INDEX`, `UV_NO_VERIFY_HASHES` and `PYTHONPATH` set: exit 0 in
  170 s, Python 3.13.18, 45 packages through `--require-hashes`, `--check` passed (panda_01, pinned hash 88bcaf49611ab954), engine
  406 MB plus 72 MB of models (Panda and UR5e, from raw.githubusercontent.com), `.zshrc` unchanged, nothing written outside
  `.nimbotics`. The launcher started an engine (health: mode engine, cgl, 0.1.0 api 1) that stopped on Ctrl+C with exit 0. With an
  engine on 17860 the installer and uninstaller both refused. With an engine on port 18871 (unseen by the port check) a re-install
  kept the older version folder because the engine held `engine.lock`, and removed it once the engine stopped. Uninstall removed
  engine, launcher, models and token, and kept the database, artifacts, log and lock file.
- ⬜ Not run in part 3: Linux and Windows installs (Linux containers ran later: see "review fixes" below), a clean Mac, a pty run of `curl | sh` starting the engine with Ctrl+C, an upgrade between
  two real versions, tampered wheel or dependency hashes against real uv (the unit tests cover only the lock and uv hashes; uv's own
  `--require-hashes` refusals are from the audit), real GitHub Release URLs. Old uv-managed Pythons are never removed when the
  Python pin changes. Two installers running at once were not guarded against (they are since D113). setuptools warns that `app.data.real` is absent from
  `packages` (the dataset still ships; `check_release.py` fails the build if it ever stops), and the build takes the newest
  setuptools, so the wheel is reproducible only for the same setuptools.

## Engine installer, test plan T2, T8, T9 and T10 ✅ (2026-11-07, branch only, nothing published or deployed)
Local runs only. Data folders for everything that ran the app were in the session scratchpad; the dev database, runs and
Menagerie checkout were unchanged before and after.
- ✅ T10 release: a scratch clone with the working tree committed there (origin removed, never pushed), conflict copies planted
  untracked (`app/engine_cli 2.py`, `app/services 2/__init__.py`, `app/model_manifest 2.json`, `app/data/real/droid_100 2.json`).
  `build_release.sh` from HEAD passed release mode; the wheel (119 entries) holds no name with a space and only
  `app/data/real/droid_100.json` under `app/data`; `shasum -c SHA256SUMS` OK; a `--test-render` build of the same HEAD gave the same
  wheel hash. A `--worktree` build of that clone was refused with four problems naming the three shipped copies.
- ✅ T2: `make test` 718 passed, 1 skipped; `make smoke` 10 of 10 arms PASS. The same suite against the installed wheel (a venv
  built from the release's `engine-0.1.0.lock` with `--require-hashes`, plus pytest, httpx and moto, which changed no locked
  version; tests copied beside no `app` source, so `app` imports from site-packages): 713 passed, 1 skipped, 5 failed or errored,
  all of them tests that read the source tree (`backend/app/model_manifest.json`, `app/data/real`, a git Menagerie checkout). With
  the wheel's own manifest and dataset copied there and the git checkout named, those 14 tests passed; two of them
  (`scipy` gone, text encodings) scan source files and so prove nothing about the wheel.
- ✅ T8: `frontend/playwright.installed.config.ts` runs the Lab against an engine installed by a real `install.sh` run (from the test
  render, `env -i`, a home with a space), started by its own launcher under `env -i` with `NIMBOTICS_SITE_ORIGIN` set.
  The e2e-split tests: Chromium 18 passed, Firefox 18 passed; in each, adding a catalog arm made the installed engine download
  ufactory_xarm7 from upstream. Over https (the site as the cloud image serves it: a static export from the API's origin, behind
  a local TLS proxy on :3443) with the engine at its default `localhost:17860`: in Playwright WebKit 27.2 the page's own fetch of
  the engine failed (`TypeError: Load failed`), the Lab showed "Safari cannot reach the engine" with no install or start line and
  no "Looking", and /engine showed the Safari note; Chromium on the same page reached the engine and the Lab used it.
- ✅ T9 deploy safety: `deploy/Dockerfile` built under amd64 emulation, local images only, then removed: the unchanged HEAD
  (`git archive` of 8087907) in 3 min 42 s and this working tree in 3 min 13 s. Both serve health in full mode (the tree adds
  `capabilities.render` and `engine`), `/`, `/lab`, `/engine` and `/library` answer 200, `psycopg`, `boto3`, `rtde_control`
  and MuJoCo 3.17.0 import (scipy is gone from the tree image), and a discover run succeeded in the tree image. All ten catalog
  model hashes computed inside each image equal `tests/pinned_models.py`, and the seeded passports and served `/api/robots` hashes
  are the same in both. With the Kinova Gen3 folder moved away, enabling gen3_01 gave the same 422 ("its model files are not on
  this server") in both and no folder came back, with the network on: a full server does not fetch from GitHub. A library-mode
  server in the tree image answered 501 and fetched nothing either.
- ⬜ Not proven: Safari.app itself (WebKit here is Playwright's build; the https page was on 127.0.0.1, not a public name); a real
  Chrome permission prompt; Firefox over https; the hosted image on Hugging Face or the VPS (only built and run here). The engine's
  per-model line said "Downloading ... (34.9 MB)" for Panda, the unpacked size in MiB, while the installer said "about 14 MB to
  download"; since D113 both give decimal megabytes on disk (37 MB; about 70 MB for both arms) and no network size.

## Engine installer, review fixes ✅ / ⬜ (2026-11-07, branch only, nothing published or deployed)
Three reviews (security, clean machine, honesty and regressions) found 11 problems. Each was checked here first (code
read, and the 404 confirmed with `curl -sI` on the release address); none was rejected. Plan in DECISIONS.md D113.
- ✅ Fixed, with tests (`make installer-test` 172 passed, 129 in part 3; `make test` 724 passed, 1 skipped):
  the installer marks only an `engine/` folder it made (a person's own `engine/src/main.c` survived install plus
  `uninstall --delete-data`); `--delete-data` deletes data only where the engine's database or log is; `$HOME/.`,
  `$HOME//`, `//` and `/.` are refused like `$HOME` and `/`; sudo is refused before anything is written, and a home
  owned by someone else names `sudo chown -R`; a damaged or moved install is rebuilt by running the install line again;
  a second install at once is refused; the port, ready-line, model-size and render messages now say only true things;
  /engine and the Lab show the one-line installer only in a site built with `NEXT_PUBLIC_ENGINE_INSTALLER=published`
  (deploy/README.md says when to set it). The same ownership, home and repair fixes are in install.ps1/uninstall.ps1.
- ✅ Real installs on this Mac (test render, real downloads, `env -i`, scratch HOMEs; dev database and runs unchanged):
  fresh install exit 0 in 23 s; home folder renamed, launcher failed (exit 126), the same install line printed
  "installing it again" and passed its check (13 s), launcher `--version` then worked; a NIMBOTICS_HOME holding its own
  `engine/src/main.c`, `.env` and `logs/app.log`: install refused before downloading, uninstall `--delete-data` kept all
  three; `$HOME/.` and `$HOME//` refused by uninstall with files kept; the line pasted twice 3 s apart: the first passed,
  the second stopped with "another Nimbotics install is already running", no lock left; uninstall then `--delete-data`
  removed `.nimbotics`. Output: "Downloading the franka_emika_panda robot model (37 MB on disk ...)", no INFO lines.
  With port 17860 held by a Python http.server the installed launcher said the Lab looks only there and that `--port`
  would not be found; on `--port 17991` its ready line said the Lab will not find it.
- ✅ Debian bookworm-slim container (removed afterwards): root with HOME=/home/t (uid 1000), real `curl | sudo sh`
  (HOME reset to /root) and `sudo --preserve-env=HOME`: all three stopped with "do not use sudo" and wrote nothing. A
  root-owned `/home/t/.nimbotics`: install and uninstall both named `sudo chown -R t '/home/t/.nimbotics'`; uninstall no
  longer says "Nothing to remove".
- ✅ PowerShell 7.4.7 in Docker (`ps_check.ps1`, with truncation): 36 checks passed, including the new ones (an
  `engine/` it did not make is refused, an empty one is taken over, `$HOME/.` and `//` refused, no data deleted from a
  folder no engine used). Parsing and helpers only: nothing has run on Windows.
- ✅ shellcheck 0.10 (sh and dash) clean on the rendered install.sh and uninstall.sh. Truncation on this Mac (macOS sh,
  dash, bash, zsh, ksh): none of the 18,400 cut-short copies of install.sh (18,402 bytes) or 7,067 of uninstall.sh
  (7,069 bytes) did anything in any shell; the whole script acted in each. The Debian and BusyBox shells were not re-run.
- ✅ `make e2e` 22 passed (adds: /engine without the flag leads with the source steps and names no release address);
  `make e2e-split` 18 passed (built with the flag); `npm test` 38 passed; `npm run lint` clean; `make smoke` 10 of 10
  PASS (it rewrites its own files in `backend/app/data/artifacts/smoke`, as always).
- ✅ The e2e-split tests against the engine installed above (`playwright.installed.config.ts`, one run per browser, built
  with the flag): Chromium 18 passed, Firefox 18 passed. The https/WebKit run was not repeated.
- ✅ Linux container runs from the earlier T3/T4 pass (installer audit), recorded here because nothing did before.
  PASS: install with GL and a 32 MB noexec /tmp, then a real discover run with an mp4, on Debian 12 arm64 (651 s),
  Debian 12 amd64 (57 s), Ubuntu 26.04 arm64 (631 s) and Fedora 41 arm64 (42 s); the no-OpenGL package message on
  Debian 12 amd64 and Fedora 41 arm64; Alpine refused as musl; a 300 MB home refused for space. FAIL, every one a
  network timeout in the container, not a product result: the no-OpenGL case on Debian 12 arm64 and Ubuntu 26.04 arm64
  (PyPI downloads timed out), and Ubuntu 24.04 arm64 (the GL packages could not be fetched, so nothing after ran).
  So Ubuntu 24.04 has no passing install, and the no-GL message is unchecked on Debian/Ubuntu arm64. /engine now names
  only the systems that passed. None of this is a Linux desktop. (Superseded by the clean-install matrix below, where
  Ubuntu 24.04 and the no-GL message on every listed system passed; /engine was updated to match.)
- ⬜ Not run or not proven: anything on Windows; Safari.app; a clean Mac; real GitHub Release URLs (the release does
  not exist); the lock and repair in install.ps1 (the lock is not ported to Windows at all); a re-run of the failed
  Linux cases; a PID reused by another program after a kill would make the lock look live until that program ends.

## Engine installer, Mac matrix T3, T5, T6, T7 ✅ (2026-11-08, branch only, nothing published or deployed)
`installer/tests/mac_matrix.sh <new scratch folder>` builds two test releases (0.1.0 and 0.1.1, the version raised only
in a scratch clone with no remote) and runs every Mac case with real uv, Python, PyPI and raw.githubusercontent.com
downloads; only the release is a `file://` test render. Final run: 32 passed, 0 failed (scratchpad `m/matrix2`).
- ✅ T3: `curl file://.../install.sh | sh -s -- --no-start` under `env -i`, HOME with a space, hostile `uv.toml`,
  `.python-version`, `UV_DEFAULT_INDEX`, `UV_INDEX_URL`, `UV_NO_VERIFY_HASHES`, `PYTHONPATH` and more: exit 0 in 17 s,
  check passed; the launcher on a free `--port` answered, Panda 88bcaf49611ab954 and UR5e 4584630a1e9bc371 equal
  pinned_models.py, a real discover run succeeded with a 119,052-byte mp4 (starts with `ftyp`, 53 frames). `.zshrc`
  and `.profile` unchanged, `.bashrc`, `.zprofile`, `.bash_profile` not created, nothing new in /tmp, /var/tmp or the
  user temp folder.
- ✅ Found and fixed by T3: uv runs `install_name_tool` on a new macOS Python. That `/usr/bin` shim wrote Apple's
  `xcrun_db` into the user's temp folder (seen: its time moved 3 s into an install), and on a Mac without the Command
  Line Tools it would ask to install them (not seen: this Mac has them). install.sh now gives uv an empty PATH for
  that one step on macOS and drops uv's warning about the skipped patch (D114). A sandbox-exec run had hidden this
  write (the tool ignores the failure), so the check is a plain before/after look at the temp folders.
- ✅ T5: with 0.1.0 installed, a wrong hash for the lock, the wheel (a valid zip with one planted module, so only the
  hash gives it away: uv said "Hash mismatch for `nimbotics-backend @ ...`"), one dependency (`six`: "Hash mismatch for
  `six==1.17.0`") and uv each stopped with a plain message and no traceback; after each the launcher still named 0.1.0,
  `--check` passed and the engine answered; then a real discover run with an mp4.
- ✅ T6: upgrade 0.1.0 to 0.1.1 kept the 0.1.0 run listed with its mp4 and ran again; the installer and uninstaller
  refused while an engine answered on 17860 (stopped in 0.3 s after); a second start said already running; a port held
  by Python's http.server was named; kill -9 mid-run, then a restart marked the run failed; Ctrl+C with an open event
  stream mid-run exited 0 in 2.3 s (limit 3 s); with `NIMBOTICS_MODEL_BASE` on a closed port the engine started and ran
  with its models present, and with the models folder deleted stopped with "The engine needs the franka_emika_panda
  robot model and could not get it ..."; a `.DS_Store` and a changed `panda.xml` were repaired from upstream; uninstall
  kept the database and runs, removed the token, created no shell file.
- ✅ Fixed by T6: a repaired model said "first start only"; it now says "again, as its files had changed".
- ✅ T7: the real `curl | sh` without `--no-start` in a pseudo-terminal: ready after 21 s, Ctrl+C (byte 0x03) stopped it
  in 0.28 s with exit 130 after uvicorn's "Application shutdown complete." and "Stopped.", no traceback, 17860 free.
  The 130 is uvicorn raising the caught SIGINT again after its shutdown; a background engine, where SIGINT starts
  ignored, exits 0.
- ✅ `make installer-test` 178 passed; `make test` 725 passed, 1 skipped; `make smoke` 10 of 10 PASS (both with
  NIMBOTICS_DB_PATH, _ARTIFACT_DIR and _UPLOAD_DIR in a scratch folder). Dev database mtime 1793912071 and 67 runs
  before and after; no ~/.nimbotics.
- ⬜ Not run: pasting the line into Terminal.app by hand (the owner's), a Mac without the Command Line Tools (the
  install_name_tool fix is proven only on this Mac and with a stand-in that fails), an Intel Mac, macOS below 26.

## Engine installer, clean-install matrix ✅ / ⬜ (2026-11-08, branch only, nothing published or deployed)
Every install below ran the real pipe `curl -fsSL file://.../install.sh | sh -s -- --no-start` under `env -i` with a
scratch HOME and NIMBOTICS_HOME, from a local TEST render (`build_release.sh --worktree --test-render`); uv, Python,
PyPI and the robot models came from the real internet. Results are simulation-verified only, never real robots.
Linux ran in Docker as a non-root user with a 32 MB noexec /tmp; every container was removed.

| Platform | Case | Result | Evidence |
|---|---|---|---|
| debian:bookworm-slim arm64 (glibc 2.36) | no GL libraries: package message | ✅ | exit 1; names `sudo apt-get install -y libegl1 libgl1`; no traceback, no launcher |
| debian:bookworm-slim arm64 | GL installed: install, --check, discover run | ✅ | egl llvmpipe; run succeeded, mp4 78,839 B starting `ftyp` |
| debian:bookworm-slim arm64 | cold first install, discover run | ✅ | re-run after the fix: exit 0 in 19 s, 219 MB received; run_20261108_051525_f196af succeeded, mp4 78,839 B `ftyp` |
| debian:bookworm-slim arm64 | same line again on a finished install | ✅ | new, after the fix: exit 0 in 1 s, "already installed; checking it again", Check passed, nothing downloaded |
| ubuntu:24.04 arm64 (glibc 2.39) | no GL: message / GL: install, run | ✅ | message names libegl1 libgl1; run succeeded, mp4 78,770 B `ftyp`; the earlier attempt's failures were DNS lookups inside the container |
| ubuntu:26.04 arm64 | no GL: message / GL: install, run | ✅ | run succeeded, mp4 78,580 B `ftyp` |
| fedora:41 arm64 | no GL: message / GL: install, run | ✅ | message names `mesa-libEGL mesa-libGL mesa-dri-drivers`; re-run after the fix: cold install exit 0 in 20 s, run_20261108_051615_258191 succeeded, mp4 78,770 B `ftyp`, same line again exit 0 |
| debian:bookworm-slim amd64 (emulated) | no GL: message / GL: install, run | ✅ | run succeeded, mp4 79,672 B `ftyp` |
| all of the above | 32 MB noexec /tmp | ✅ | every install with GL exited 0 |
| alpine:3.20 arm64 | musl refused at once | ✅ | exit 1, one line, nothing written |
| bookworm arm64, 200 MB HOME | disk-space message | ✅ | before the fix the message was right but uv (31 MB) was left behind; after: "needs about 1024 MB free ... only 199 MB is free.", only `engine/.nimbotics-engine` left |
| bookworm arm64, 20 MB HOME | disk-space message | ✅ (was ❌) | before: exit 2 with raw `tar: ... No space left on device`; after: exit 1, "needs about 1024 MB free in /home/t/.nimbotics, and only 19 MB is free.", no tar line, only the mark file left |
| macOS 26 arm64 | T3 install with hostile env, space in HOME; health, pinned hashes, discover run; Ctrl+C; shell files | ✅ | re-run after the fix (mac_matrix.sh, then T3 alone): exit 0 in 19 s; panda 88bcaf49611ab954, ur5e 4584630a1e9bc371; run_20261108_052114_1fa276 succeeded, mp4 119,052 B, 53 frames |
| macOS 26 arm64 | T3 nothing written outside the scratch HOME | ✅ (retry 1) | the matrix run saw another program's Playwright and tsx temp folders (`inroad-e2e-*`, gone a minute later; neither tool is used by the installer); T3 alone straight after: nothing new |
| macOS 26 arm64 | T5 wrong lock, wheel, dependency and uv hashes | ✅ | each stopped with a plain message; 0.1.0 kept working; a discover run after |
| macOS 26 arm64 | T6 upgrade, refusals, already running, port taken, kill -9, Ctrl+C mid-run (2.4 s, limit 3 s), model source unreachable, repair, uninstall | ✅ | all passed in the re-run matrix (31 of 32; the one fail is the T3 row above) |
| macOS 26 arm64 | T7 real `curl \| sh` in a pty, Ctrl+C | ✅ | ready after 23 s, stopped in 0.3 s, exit 130 after "Application shutdown complete." (owner to decide whether 130 is fine) |
| macOS 26 arm64 | T7 by-hand paste into Terminal.app | ⬜ | left to the owner |

- ✅ Fixed (D115): the free-space check ran only after uv was downloaded and unpacked, so a home under about 31 MB
  ended with tar's own errors and exit 2. install.sh now decides before any download (`nb_plan`) whether the version
  is already installed and still starts, and checks space only when it must build; an unpack or move of uv that
  fails stops with "could not unpack uv into ... is the disk full?". Tests first: 3 new cases on sh and dash (2 failed
  before the fix, 1 guards the re-run path); `make installer-test` 184 passed, shellcheck clean, `make test` 725
  passed, 1 skipped, `make smoke` 10 of 10 PASS (data paths in a scratch folder).
- ⬜ Not done: install.ps1 still checks space after uv (never run on Windows); a Linux desktop with a real GPU; Ctrl+C
  and uninstall inside the containers; Intel Mac; real GitHub Release URLs (the release does not exist). The Ubuntu
  24.04, Ubuntu 26.04 and emulated amd64 rows ran before the D115 change to install.sh and were not re-run after it;
  only bookworm arm64 and Fedora 41 arm64 were.
- The /engine sizes (`MEASURED_DISK_KIB` in frontend/lib/engineInstall.ts: uv 27,020 KiB, Python 71,016 KiB, engine
  317,848 KiB, models 68,508 KiB, about 500 MB) are `du -sk` of one real `install.sh --no-start` of a test render on
  this Mac, under `env -i` with an empty HOME (2026-11-07). Linux sizes were not measured.
- Audit fixes after the matrix: `mac_matrix.sh` now records a FAIL row when a section script stops before printing
  its table (it used to drop that section silently); the engine log also blanks `access_token=`/`api_key=`-style
  values, `x-api-key:` headers and cookies (test first); the Safari text says what happened rather than why, since
  Safari.app itself is untested; the model_fetch docs and D109 now say a missing folder under a user-chosen root is
  downloaded. T7's exit 130 after Ctrl+C is the usual exit status for an interrupted program, so it stays.
- The full-site e2e server (frontend/playwright.config.ts) had no `NIMBOTICS_UPLOAD_DIR` of its own, so it used the
  dev upload folder, or whatever the shell exported; with `make test`'s uploads in that folder the example-arm upload
  was refused as a duplicate (seen). It now uses `.e2e-data/uploads`, wiped on each run.
- Final run, 2026-11-08, data folders exported to a scratch folder: `make test` 726 passed, 1 skipped; `make smoke`
  10 of 10 PASS; `make installer-test` 184 passed; `make e2e` 22 passed (after the upload-folder fix; 1 failed
  before it); `make e2e-split` 18 passed; `npm test` 38 passed; lint and tsc clean. Dev database and its 67 runs
  unchanged before and after.

## Repo and folder renamed to nimbotics ✅ (2026-11-12)

- GitHub repo `adamzeineldin/agentnet` → `adamzeineldin/nimbotics` (`gh repo rename`; old addresses redirect), local
  folder `Github_Projects/agentnet` → `Github_Projects/nimbotics`, `origin` updated. Copied instructions, the
  release base and deploy scripts use the new name (D116). The `agentnet-demo` codespace is unchanged.

## Nimbotics Cloud subscription ✅ code, 🟡 not live (2026-11-17)

- The engine stays free; a Stripe monthly subscription buys the cloud feed (pulling the Library's skills into an
  engine) and sharing to the cloud. Browsing stays free. Off by default (`NIMBOTICS_BILLING`), so every existing
  site behaves as before (D117, review fixes D118).
- Backend: `services/billing/` (settings, Stripe over httpx, webhook signatures, subscription store, entitlements,
  webhook handling), `api/billing.py` (status, checkout, portal, webhook), `api/cloud.py` (the paid feed),
  `/api/imports` checks the subscription, the engine's pull sends its token to the feed and falls back to the public
  list on an older Library. Deploy scripts pass the four billing settings; `deploy/README.md` says how to turn it on.
- Frontend: a Nimbotics Cloud card on /engine (price from Stripe, state, Subscribe, Manage billing, test-mode badge,
  waits for the webhook after Checkout); the Lab links to it when a pull or share answers 402.
- Checked: `tests/test_billing.py` 41 passed (fake Stripe over httpx.MockTransport; removing the access check fails
  12 of them); `npm test` 41 passed; lint and tsc clean. In the browser, a library-mode site with billing on and a
  dummy test key showed the card's signed-out, test-mode and cancelled states. Signing in, a real Checkout and a real
  webhook were **not** tried: there are no Stripe keys yet.
- Not done: Stripe account, product and keys; a live test with the Stripe CLI; deploying.

## Cleanup and docs refresh ✅ (2026-11-17, branch only, not deployed)

- Removed dead code nothing imported: `RunStepper.tsx`, `transfer/RunStory.tsx`, `transfer/TaskSketch.tsx`, the
  `TaskSketch`/`PlacementSketch` views left in `hood/Sketches.tsx`, `baseInTask` in `lib/placement.ts`, the
  `startRealReplay` and `createLibraryReport` API wrappers (their backend routes stay), `base_waypoints_to_task` in
  `route_planner.py`, and an unused import in `test_verifier.py`.
- Removed `docs/SUBMISSION.md` (the hackathon checklist; the hackathon ended 2026-11-10).
- README rewritten for the library/engine split, the installer, the verifier and Nimbotics Cloud; ARCHITECTURE.md
  gains a Library/engine section; KNOWN_LIMITATIONS.md drops the Hugging Face line and adds engine/billing limits;
  `frontend/README.md` replaces the create-next-app text; `.env.example` lists the mode, engine, verifier, billing and
  URSim settings it was missing.
- Local only (all gitignored): deleted 3,188 `* 2*` sync copies in build folders, 102 `.DS_Store` files and the stale
  `agentnet_backend.egg-info`.
- Checked: `make test` 769 passed, 1 skipped (767 in the first run, with data folders in a scratch folder); `make smoke` 10 of 10 PASS; `npm test`
  41 passed; `npm run lint` and `tsc --noEmit` clean. `make e2e` was not re-run. Running test_transfer.py before
  test_discover_api.py fails one test (the session test database keeps the published UR5e skill); suite order passes.

## Hosted site to Google Cloud Run ✅ code, ⬜ not deployed (2026-11-17, branch only)

- `deploy/library.Dockerfile`: website + Library API only (`NIMBOTICS_MODE=library`), no URSim, models or OpenGL;
  478 MB instead of the URSim image. `deploy/library_start.sh` refuses to start without Postgres, R2, the session
  secret, the public address and the origin secret. `deploy/cloudrun.sh build|first|update` builds the last commit for
  amd64, checks the image refuses to start without settings, pushes to Artifact Registry (two newest images kept,
  about 5 cents a month over the free 0.5 GB) and deploys scale-to-zero, 1 vCPU / 1 GiB, one instance.
- Shares (`POST /api/imports`) now upload their files to R2 before answering; a store failure saves nothing and
  answers 503 `store_unavailable` (D119). New `NIMBOTICS_ORIGIN_SECRET` guard: the hosted site answers only requests
  carrying Cloudflare's `x-nimbotics-origin` header, because the run.app address is public.
- The daily model-call cap is kept in a `daily_counts` table, so cold starts cannot reset the `MODEL_API_KEY` bill's
  ceiling. Sign-in, sign-up and import limits stay in memory (best effort; one instance, reset by a cold start).
- A code review found no critical or high issues; its two medium and two low findings are fixed (memory back to
  1 GiB, one instance, persistent model-call cap, a start check that requires the refusal text, rollback errors
  logged while the engine still gets 503).
- deploy/README.md "Google Cloud Run": project and budget, `first`, the Cloudflare DNS, Origin, Redirect and Transform
  rules, checks, and retiring the old server.
- Checked: `make test` 786 passed, 1 skipped (19 new tests: 10 in test_origin_secret.py, 6 in test_daily_counts.py, 3 in
  test_library_link.py, each run failing first); `make smoke` 10 of 10 PASS. The amd64 image run locally against the cloud-dev stand-ins
  (Postgres + moto S3): ready in about 3 s under emulation, idles at 160 MiB, `/api/health` says `library` with the
  header and 403 without, `/` and `/engine` serve, an account made on one container signs in on a fresh one, and
  SIGTERM stops it in about 1 s. With no settings it exits 1 and names each missing one.
- 2026-11-18, deployed: GCP project `nimbotics` (billing already on; a $1 budget alert added), region `us-east4`
  next to Neon (AWS us-east-1), settings copied from the Hetzner server unseen. The service serves the same 11 public
  skills as the live site from Neon and R2, refuses requests without the secret, and logged no warnings.
- Cloudflare: www redirect rule (308) and a request header rule added. The Origin Rule plan failed (Host rewrite is
  Enterprise-only), so a Worker now fronts the site instead (D120); sign-in limits read the visitor's address it
  sends. `make test` 804 passed, 1 skipped (the folder also held another session's uncommitted robot-profile
  work); Worker tests 5 of 5.
- 2026-11-18, cut over and retired: the Worker took nimbotics.net with no gap (health `library`, pages, assets, 11
  skills, Google sign-in redirect and www 308 checked live). Before retiring Hetzner, every run in the database was
  found in R2; 4 run folders on its disk had no database record and were left. Its containers were stopped, the
  server powered off (site unaffected), then deleted with both primary IPs. The Cloudflare tunnel and its two DNS
  records still exist but lead nowhere; the Worker answers first.

## Any robot can be uploaded: profiles for wheels, base, motors and sensors ✅ (2026-11-18, branch only, not deployed)

- Every upload now gets a robot profile read from its model (D121): kind, base (fixed / floating / planar), wheels
  (radius, driven, caster or steered), drive layout, limbs, motors and instruments. A wheelchair is no longer refused:
  it is stored as a model with its profile. An uploaded arm keeps the profile of the whole robot it came on.
- Sensors are grouped into instruments (IMU, range beams, camera with resolution, joint sensors, force/torque, touch,
  pose). Sensors a URDF declares only in Gazebo tags are listed as declared and not simulated.
- `POST /api/robots/upload?mode=auto`; `RobotPassport.profile` (schema 1.2, recomputed at the next engine start) and
  `StoredModel.profile`. Library: the model card, the robot page ("The whole robot") and the upload result show it.
- A code review found one high issue (a "nan" or "1e999" in a URDF sensor tag crashed the upload) and five medium ones
  (name matching "wheelchair" as a wheel, a square part passing as round, a visual-only shape hiding the wheels, a
  limited caster swivel read as steering, a UTF-16 file slipping past the DOCTYPE check). All are fixed with tests.
  Left as is: detection cost grows with joints x shapes (fine for the 20 MB upload limit; not measured on a huge model).
- Checked: `make test` 811 passed, 1 skipped (21 new tests in test_robot_profile.py, each run failing first);
  `make smoke` 10 of 10 PASS; frontend `npm test` 46 passed (5 new in profileWords.test.mts), `tsc` and `eslint` clean.
  In the browser against a throwaway local database: a sample wheelchair uploaded through the form was stored with 4
  wheels (2 driven, 2 casters), differential drive, 2 motors and 4 instruments; a sample URDF chair listed its 3
  declared sensors as not simulated; an uploaded mobile arm's page shows the whole robot.
- Not done: nothing other than an arm can run tasks yet (no navigation planner or driving controller); sensor readings
  and camera frames are not recorded during runs; no dataset export; no way to declare a sensor the model file leaves
  out; tested on hand-written sample models only, not on a real wheelchair URDF with meshes; xacro is not expanded.

## Run recordings, more robot kinds, a stability fix for uploaded arms ✅ (2026-11-18, branch only, not deployed)

- Every motion check and every final execution of a discover or transfer run now stores a recording (D123): joint
  state, joint targets, motor commands, end-effector position, every sensor in the robot's model and a clip from
  each of its cameras, one sample per video frame, with labels, units and the run's verdict. Failed executions are
  recorded and labelled failed.
- Recording reads a copy of the simulated state, so it cannot change a run: a test asserts the execution result is
  identical with and without it. A recording that breaks or cannot be written never fails the run.
- Run page: a "Recorded data" section lists the streams, plays the robot's camera clips and offers the two downloads.
- Shared runs keep the recording's numbers on the engine; the Library copy carries the summary and the clips.
- Robot kinds (D121 updated): arm, multi_limb, mobile_base, mobile_manipulator, legged, aerial, other. New test
  cases: humanoid, quadrotor, car with steering, hand, a base that drives on joints (with and without an arm), an
  arm on a rail, a gripper, a quadruped beside a loose object, a bolted-down gantry, a free body whose limbs do not
  reach the ground, a one-legged hopper, adhesion motors.
- Found while testing: the shipped example arm went unstable 0.036 s into its motion check (already so on the
  committed code). Fixed in `uploads.normalize` (implicitfast when Nimbotics adds servos); it now passes at 0.12 mm.
- A second code review found one high issue (a recording failure crashed a verified run) and several medium ones
  (camera frames held in memory, the end-effector stream labelled base frame, a loose object hiding the robot's
  base, a gantry read as a driving base, a floating hand read as legged). Fixed with tests, except the ones listed
  under "Not done".
- Checked: `make test` 837 passed, 1 skipped, 2 failed. The 2 failures are in tests/test_engine_cli.py, which other
  in-progress work in this checkout is editing (the Mac app); that file passes when run again by itself (22 passed).
  New here: 10 tests in test_recording.py, 15 more in test_robot_profile.py (36), 1 in test_uploads.py, and
  test_library_link.py updated for what an engine now sends. `make smoke` 10 of 10 PASS. Frontend `npm test` 50
  passed, `tsc` and `eslint` clean. In the browser against a throwaway local database: an uploaded arm with an IMU,
  a range sensor, a joint sensor and a wrist camera ran a motion check, and its run page showed 87 samples, 9
  streams and a playable 160 x 120 wrist clip.
- Not done: physics tries and data replays are not recorded; no depth images; no export to a training format
  (LeRobot or similar); recordings are not sent to the Library; arms uploaded before the integrator fix are not
  migrated; only arms run, so no recording exists yet for a wheelchair, drone or legged robot; the robot-kind tests
  use hand-written models, not real manufacturer models.

## The engine as a Mac app; the site shows a placeholder instead of `git clone` ✅ (2026-11-18; placeholder live as Cloud Run revision nimbotics-00003-4df, commit 2bf9bcf; app local only)

- Site: a build without `NEXT_PUBLIC_ENGINE_INSTALLER=published` (every build so far) no longer shows the source steps
  (`git clone`, `make engine`) anywhere. /engine and the Lab show "The engine download is coming soon" instead, and
  the Lab's messages drop install and terminal wording. The Lab still looks for an engine, so a Mac app being tried
  on this computer is found. The Mac app is not linked from the site, at the user's request (D122).
- `make mac-app OUT=<new folder>` (installer/mac/build_app.sh) builds `Nimbotics Engine.app` and a .dmg: a menu-bar
  app (Swift 6, AppKit) holding Python 3.13.18 and the hash-locked engine packages from the installer's own release
  build, 334 MB (111 MB .dmg). Menu: status, Open the Lab, Show Runs and Files, Show the Log, Restart, Quit. Signed ad
  hoc only, so Gatekeeper rejects it on other Macs until it is signed with a Developer ID and notarized.
- Engine: started by the app (`NIMBOTICS_LAUNCHER=mac-app`) it stops when the app's end of its stdin closes, so a
  crashed or killed app leaves no engine on the port. Stopping no longer fails when its output pipe is already closed
  (it used to hang on a broken pipe before telling uvicorn to exit; a closed terminal could do the same).
- A code review found two high issues (output lines lost at exit or split UTF-8 reads; a quit that could wait
  forever) and seven medium ones (orphaned engine, `-I` ignoring PYTHON* variables, stale output after a restart,
  nested alerts, shallow signing, contradictory Lab wording, dead code); all are fixed. Testing then found a quit
  deadlock on SIGTERM (terminate called inside a main-queue block), also fixed.
- Checked: on this Mac (macOS 26.6, M4 Max) first start ready in 5 s including the models download, later starts in
  1.0-1.6 s; a real discover run on Panda and on UR5e succeeded with video; force-kill, SIGTERM and Quit each stop the
  engine within about a second and leave no process; a library-mode site's Lab found the app's engine. `make test` 840
  passed, 1 skipped (3 new in test_engine_cli.py, each failing first); `make smoke` 10 of 10 PASS; `make
  installer-test` 190 passed (6 new in test_mac_app.py); frontend `npm test` 50 passed, `tsc` and `eslint` clean.
  `make e2e` was not re-run (its /engine test was rewritten for the placeholder).
- Not done: Developer ID signing and notarization; the app has not been opened on a second Mac or from a quarantined
  download; no auto-update; no login item; the test build used `--worktree`, so it also holds the folder's other
  uncommitted work (robot profiles, recording).

## The robot reader and uploads tested on real manufacturer models ✅ (2026-11-18, branch only, not deployed)

- With the user's go-ahead, `backend/scripts/fetch_test_models.sh` fetched every robot folder of the pinned MuJoCo
  Menagerie commit (69 folders, 2.3 GB) into `backend/.model_zoo/` (ignored by git and Docker, never read by the
  app, no `.py` files checked out). `tests/test_model_zoo.py` pins what each robot is and skips without the folder.
- The reader was run on all 215 model files that load. No crash; slowest read 40 ms. It misread five kinds of robot,
  each now fixed with a small fixture in `tests/test_robot_profile_shapes.py` (D124): a wheeled humanoid lost its arms
  (RB-Y1), a humanoid with hands lost its arms (Unitree G1), a human model and a planar walker read as driving bases,
  an omni robot's rollers were taken for its wheels (Robot Soccer Kit), and wheels driven through a tendon read as
  undriven (Stretch 2).
- Every folder was then zipped whole and sent through `POST /api/robots/upload`. That found a simulation bug: arms
  whose model cancels gravity itself (`gravcomp`: Flexiv Rizon 4, AgileX Piper, I2RT YAM) were compensated a second
  time by the servo command, pushed up by their own weight, and refused for moving 10 to 18 mm while holding still.
  The servo now feeds forward only what the model does not cancel; those arms hold within 0.5 mm with the maker's
  own servos. No catalog arm uses `gravcomp`, so catalog runs are unchanged.
- Two upload bugs from the same sweep are fixed: a URDF in the folder was chosen over the MuJoCo scene, and a part
  attached from another file lost its meshes when the scene was written out. A refusal for several top-level models
  now names them. Result then: 34 of 69 folders stored as they are (30 before); 19 asked which limb is the arm; 8
  hold several top-level scenes; 5 are over the size limits; 3 are refused for other stated reasons
  (docs/KNOWN_LIMITATIONS.md).
- At the user's call, a legged robot whose candidate limbs are all legs it stands on is no longer asked which limb
  is the arm: it is stored as a model (`fleet.upload_robot`, `robot_profile.stands_on_all`). The refusal keeps the
  no-arm wording, so the upload form stores it with no frontend change. Now 44 of 69 are stored and 9 are asked
  (two-armed robots, humanoids with arms, Stretch 2). Naming a leg as `tool` still runs it as an arm (checked).
- A code review of these changes found one performance problem (the wheel finder took 12 s on a 2,000-joint rope
  model and runs on the simulation worker; it now reads the tree once, 0.6 s including the compile) and four
  misreads (a short arm beside a head was dropped, a motor-driven gantry read as a free body, toe-in read as omni,
  a same-named mesh in two folders was not found); all fixed, each with a test that failed first.
- Checked: `make test` 977 passed, 1 skipped (one earlier run had a timeout in `test_transfer.py`, which passes
  alone in 3 s and passed in the two full runs since); `make smoke` 10 of 10 PASS; frontend `npm test` 51 passed,
  `tsc` and `eslint` clean. New: test_model_zoo.py, test_model_zoo_upload.py, test_robot_profile_shapes.py,
  test_gravity_compensation.py, test_upload_layouts.py. The first reader fixes were written after their tests but
  the tests were not run red first; the misreads they cover were seen on the real models beforehand.
- Not done: the frontend was not opened in a browser for the new wording (rollers, carried limbs, omni); `make e2e`
  not re-run; only arms run, so no real quadruped, drone or wheeled base has been simulated moving; the 20 MB and
  80 MB upload limits are unchanged and are a product call; a humanoid's legs are still offered beside its arms; Menagerie has no tracked, snake, underwater or soft robot.

## The Lab inside the Mac app, first part 🟡 (2026-11-20, branch only, nothing published or deployed)

- D125 (the user's call): the app holds the Lab and the engine; the hosted site keeps the website and the Library
  database only. Browsing the Library on the site stays free; using it from the app needs Nimbotics Cloud.
- Engine: with `NIMBOTICS_LAB_DIR` it serves the Lab's pages, `/` goes to `/lab`, and health says `engine.lab`.
  7 new tests in tests/test_engine_lab.py, written first and seen failing.
- App: `build_app.sh` builds the pages into `Resources/lab`; `EngineApp.swift` shows them in a "Nimbotics Lab"
  window (WKWebView) and no longer opens nimbotics.net/lab in a browser. Links that leave the engine open in the
  browser. 4 tests in installer/tests/test_mac_app.py rewritten first.
- Checked on this Mac: `make mac-app OUT=/Users/<me>/nimbotics-app ARGS=--worktree` built and signed the app (337 MB,
  112 MB .dmg); opened, its engine answered in 3 s with `lab: true`, `/lab` returned the page, and a window titled
  "Nimbotics Lab" was on screen. The live Library answers the app's origin (CORS) on `/api/health`.
- `make test` 984 passed, 1 skipped; `make installer-test` 193 passed; `make smoke` 10 of 10 PASS. The frontend's
  code did not change, so its tests were not re-run.
- Not checked: what the window shows (no screen access from the build session), a run started from the window,
  an upload or a download through the window.
- Not done: taking the Lab off the hosted site; `make e2e`.

## Signing in from the app ✅ code, ⬜ not deployed (2026-11-20, branch only)

- The app connects to a Library account through the browser (D125): the Lab's "Connect to my account" starts a
  pairing on the engine, the browser opens the Library's new /connect page, the person signs in there, checks an
  8-letter code against the one in the app and approves, and the engine collects a personal token. The app never
  sees a password or a cookie. A reloaded Lab picks a waiting request up again.
- Library: `api/pairings.py`, a `pairings` table, capped per day, 10 minutes each, one use. Engine:
  `/api/link/pairing` (start, read back, claim). Site: `app/connect`. Lab: `components/lab/AppConnect.tsx`.
- Tests written first and seen failing: 15 in tests/test_pairing.py (wrong secret, second person, expiry, unknown
  id, daily cap, one use, the engine's side) and 6 in lib/inApp.test.mts.
- Checked by hand on this Mac with a throwaway Library (library mode, its own database) and an engine on port
  17861 serving the Lab: clicked Connect in the Lab, the /connect page asked for sign-in, a test account saw the
  code and approved, and the engine then reported "connected" under that account's name.
- `make test` 999 passed, 1 skipped; `make installer-test` 193 passed; `make smoke` 10 of 10 PASS; frontend
  `npm test` 57 passed, `tsc` and `eslint` clean.
- Not checked: the same flow inside the Mac app's window (the build on this Mac predates it), and against the live
  Library, which does not have these endpoints until it is deployed.
- Found: an output folder on the synced Desktop breaks signing ("detritus not allowed"); build outside synced
  folders. `make mac-app OUT=~/...` fails because the Makefile quotes OUT; give a full path. Next 16.4.3 reports
  a known security vulnerability and recommends `next upgrade`; not upgraded yet.

## The Lab is off the public website ✅ code, ⬜ not deployed (2026-11-21, branch only)

- On any address that is not this computer's own, the pages no longer look for an engine: /lab shows "The Lab is in
  the Nimbotics app" with a link to the Library, and adding a robot or a motion check shows a short note (D125).
  The app's pages and local development are unchanged.
- 3 tests in lib/workspacePick.test.mts written first and seen failing. Frontend `npm test` 60 passed, `tsc` and
  `eslint` clean. The backend did not change after the last full run (999 passed).
- Checked in a browser: the static export of the site, opened on this Mac's network address (not a loopback
  address, like the public site), showed the card on /lab and made no request to port 17860.
- Not checked: /present's "Run live" wording on the public site; `make e2e` and `make e2e-split` (the split run
  expects the old Lab on a library site and will need updating).
- Not done: deploying it. nimbotics.net still serves the old Lab page.

## New look for the website and a new home page ✅ live (2026-11-26; Cloud Run revision nimbotics-00004-xxv, commit c6d8c11 on branch deploy/redesign)

- The whole site is dark navy with a pale blue accent, in Instrument Sans; the old logo is kept with both dots blue (D126).
- Home page: a grid of squares that forms four robots in turn, tabs for what the app does with a task (replay,
  adapt, learn, record), and a schematic graph of what saving skills changes. The graph has no numbers and says so.
- The story and questions moved from the home page to /how-it-works, linked from the footer.
- Sign-in button and pages restyled. Icon, favicon, Apple icon and the link-preview image redrawn; share title and
  description rewritten.
- Checked in a browser on the local site: home (hero animates, all four tabs switch), /blog, /library, /signin.
- `make test` 999 passed, 1 skipped; `make smoke` all robots PASS. Frontend `npm test` 60 passed, `tsc` and `eslint`
  clean, and the two end-to-end tests for the home page and /how-it-works pass; the rest of `make e2e` was not run.
- Deployed at the user's request with `deploy/cloudrun.sh update nimbotics us-east4`, from `deploy/redesign`: the live commit
  (e74a982) plus the redesign commit alone, so 08fd054 (any-robot uploads, recordings) is still not live. The first
  push dropped its connection and the retry went through. Checked on nimbotics.net: headline, 4 tabs switching, hero
  animating, sign-in button, /blog /library /signin /how-it-works and the preview image all answer 200, no console errors.
- The previous image (2bf9bcf, revision nimbotics-00003-4df) is kept for a rollback.
- Not decided: whether to delete `components/ParticleArm.tsx`, now unused. Next 16.4.3 still reports a known vulnerability.

## Lab sensor wiring for arms ✅ (2026-11-30, branch only)

- Backend (D127):
  - `services/uploads.py`: when non-servo actuators on an uploaded arm are replaced by Nimbotics position servos, any MuJoCo `mjOBJ_ACTUATOR` sensor (`actuatorpos`/`actuatorvel`/`actuatorfrc`) targeting them is retargeted to `nimbotics_<joint>` instead of breaking compilation; upload notes list the simulated onboard instruments kept for recording.
  - `models/robot.py` & `services/fleet.py`: `RobotSummary` now carries `instruments` from `passport.profile.instruments` (empty default for older passports).
  - `services/robot_instruments.py`: added `observation_summary` (separating simulated vs URDF-declared instruments and flagging onboard perception `camera`/`range` and contact sensing `force_torque`/`contact`) and `sensor_compatibility`.
  - `services/capsules.py` & `services/transfer.py`: capsules record `source_sensors` and `perception_for_policy` in `requirements`; transfers include an advisory `"sensors"` compatibility check (warns when the target lacks source sensor streams or notes when the target has no onboard perception, without blocking physics).
- Frontend (D127):
  - `components/lab/Lab.tsx`, `RobotMenu.tsx`, `robots/AddRobot.tsx`, `robots/UploadRobot.tsx`: inline `+ Add arm` / upload flow directly inside the Lab (talking to the Lab's engine backend, reloading and selecting the added/uploaded arm), sensor counts in the robot menu, detected sensors shown after arm upload, and a downloadable sensed example arm (`public/examples/nimbotics-sensed-arm.xml` with wrist camera, IMU, force/torque, rangefinder, and joint encoders).
  - `components/lab/SensorBar.tsx` & `lib/sensorWiring.ts`: shows the selected arm's simulated vs URDF-declared sensors and honest observation readiness for training/policy deployment.
  - `components/lab/Decision.tsx`, `RunPanel.tsx`, `run/RecordingPanel.tsx`, `run/RunSteps.tsx`: flags teacher→learner sensor mismatches before adapting, shows the `"sensors"` compatibility check in run steps, and renders `RecordingPanel` (auto-opened when robot cameras or sensor streams were captured) right inside the Lab.
- Checked: `pytest backend/tests` 1003 passed, 1 skipped (4 new in `backend/tests/test_sensor_wiring.py`: observation summary, sensor compatibility, actuator-sensor retargeting + motion check, and sensed example arm upload → discover → recording → transfer-to-UR5e warning); `make smoke` 10 of 10 PASS; frontend `npm test` 68 passed (8 new in `frontend/lib/sensorWiring.test.mts`), `tsc --noEmit` and `eslint` clean.
- Not done: rebuilding `Nimbotics Engine.app` (`make mac-app`) to bundle the updated Lab pages, or closed-loop policy training/inference consuming the recorded sensor streams.


