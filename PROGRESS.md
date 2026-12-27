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
  `retarget_only`, `agentnet_offline` with matched budgets (≤3 rollouts, same start, same candidate set,
  lazy evaluation); raw rows, per-family/all/common summaries, paired per-scene comparison. `agentnet_meta` not run.
- ✅ `POST/GET /api/benchmarks`; `make benchmark` writes `docs/EVALUATION_RESULTS.md` from the stored run.
- ✅ Measured (run `run_20261027_004624_6244c9`, deterministic on re-run): success 17/20 baseline, 10/20 retarget,
  17/20 AgentNet. AgentNet fewer kinematic evaluations on 11 scenes, more on 6 (negative transfer on the roof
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
- ⬜ Optional: Meta Muse Spark run (needs `MODEL_API_KEY` and your go-ahead to spend).
- ⬜ Record the 2–3 min video and submit.

## Evaluation statistics ✅ (2026-12-27)
- ✅ `services/eval_stats.py`: 95% Wilson intervals, exact McNemar (success) and sign test (kinematic evaluations),
  stored in the benchmark run pooled and per family; shown in the generated report and on the Evaluation page.
  Runs recorded earlier still display, without the new fields.
- ✅ Benchmark re-run (`run_20261227_040334_eeccb0`): all counts identical to the October run.
- ✅ 111 backend tests (7 new), `make smoke` and 7 Playwright tests pass.
- Result: AgentNet's effort gain holds on wall_reach_v1 (9 vs 1, p = 0.021, uncorrected), not on wall_roof_v1
  (2 vs 5, p = 0.45) or pooled (11 vs 6, p = 0.33). Retargeting loses 7 scenes to the baseline (p = 0.016).
