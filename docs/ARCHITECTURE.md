# Architecture

## Library and engine (D104 to D118)

```
 Browser (nimbotics.net pages)
    │ reads, sign-in, sharing             │ every simulation
    ▼                                     ▼
 Library server  (NIMBOTICS_MODE=library)   nimbotics-engine  (NIMBOTICS_MODE=engine, 127.0.0.1:17860)
   Postgres + S3/R2 (or SQLite + folders)      SQLite + local folders, its own robot models
   public skills, robots, blog, accounts       Simulation worker (1 thread) — see below
   /api/cloud feed, /api/imports  ◀──token──── pull skills / share runs (paid when billing is on)
   /api/verifications  ◀──────────────────── make verify (re-runs public skills, posts verdicts)
   /api/billing  ◀──▶ Stripe (off unless NIMBOTICS_BILLING=stripe)
```

- One backend, three modes ([backend/app/modes.py](../backend/app/modes.py)). `full` does everything on one server
  (local dev and the current live site). `library` never simulates and answers simulation routes with a pointer to
  the engine. `engine` answers only `localhost`/`127.0.0.1` Host headers, lets the hosted site's origin call it, and
  refuses state-changing requests from other origins (`EngineOriginGuard`).
- The website decides where each run goes from the two `/api/health` answers (`NEXT_PUBLIC_API_BASE` and
  `NEXT_PUBLIC_ENGINE_BASE`); a `library` site sends everything that simulates to the engine (D105, D106).
- An engine links to the Library with a personal token, pulls public skills, and shares runs labelled with where
  they ran (D107). Billing gates the feed and sharing, never browsing (D117, D118).
- The installer (`installer/`) builds a release that installs uv, a pinned Python and the engine wheel, then fetches
  the pinned robot models with hash checks (D109 to D115).

## Simulation core

```
Website ──HTTP/SSE──▶ FastAPI (full or engine) ──submit──▶ Simulation worker (1 thread)
                        api/robots, runs, skills…            scene → RobotAdapter → IK → execute_path → render
                          │                                            │
                          └──── Registry (passports, runs, skills) ◀───┘   artifacts/ (MP4, PNG)
```

- **scene.py** builds the MJCF with `MjSpec`: Menagerie scene + Nimbotics TCP site (if needed) +
  obstacle boxes (collidable) + target/waypoint marker sites (visual only).
- **robot_adapter.py** discovers joints/actuators/EE from the compiled model; FK, Jacobian, servo
  commands, contact classification, kinematic collision screening.
- **kinematics.py** DLS position IK. **simulation.py** speed-limited interpolation, physics execution
  with adaptive settle, dense path screening.
- **passports.py** builds `RobotPassport` (model facts + sampled workspace + IK probes, provenance-tagged).
- **jobs.py** single worker, run creation, typed events; any exception becomes a `failed` run.
- Run status vocabulary: `queued → profiling → retrieving → checking → proposing → planning →
  simulating → selecting → executing → verifying → publishing → succeeded | failed`.

## Skill discovery

```
generate_task(seed) ─▶ TaskSpec (task frame) ─▶ world_scene(placement) ─▶ MjSpec model
                         │
 generate_candidates ─▶ 10 RouteCandidates ─▶ evaluate_candidate:
                         IK tracking → continuity → kinematic screening → clearance  (route_planner.py)
                         │ feasible, sorted by cost
                         ▼
 physics_rollout × top-3 (fresh MjData each) ─▶ select lowest-cost verified
                         ▼
 re-execute winner with FrameRecorder ─▶ verify (incl. reproduces rollout) ─▶ capsule draft in run.results
                         ▼
 POST /api/skills {run_id} ─▶ publish_from_run ─▶ skills table (lineage via parent_skill_id)
```

## Cross-robot transfer

```
POST /api/transfers {source_skill_id, target_robot_id, scene_seed?}
  retrieving  registry.get_skill  ─▶ capsule (task-frame geometry, strategy, source outcomes; no joints)
  profiling   task (stored or regenerated) placed in target base frame; target solves its own start pose
  checking    compatibility vs target passport (advisory)
  proposing   prior_order(candidates, capsule)            (transfer.py)
  checking    evaluate_all on target kinematics           (candidate_search.py)
  simulating  rollout(order = prior, budget = 3)
  selecting   first verified in prior order
  executing / verifying  → adaptation capsule draft (parent_skill_id, lineage) → POST /api/skills
```

## Collective Imagination and reasoning

```
evaluate_all (target kinematics) ─▶ ReasoningContext (task, capsule, both passports, kinematic results, prior)
  provider.propose_strategies ─▶ validate_ranking ─▶ order
     OfflinePlanner | MetaMuseProvider (tools: inspect_robot, inspect_skill, check_candidate,
                                        summarize_failure, submit_ranking; ≤4 rounds; JSON-schema final)
  imagine: for each feasible id in order (≤ budget): fresh reset → physics_rollout → thumbnail + trace
           failed future → provider.revise_strategy (bounded)
  select first verified in final order ─▶ execute_and_verify ─▶ adaptation capsule
  results.reasoning: provider used, calls, tokens, cost, offline expected selection, changed_selection_vs_offline
```

## Evaluation

```
benchmark.run_benchmark
  dev library: discover_headless(panda, dev seeds × families)   (in memory, never published)
  for each held-out scene: prepare(ur5e) once → retrieve nearest same-family capsule
     run_variant(order) for baseline_no_sharing | retarget_only | nimbotics_offline
        lazy: kinematic stages → physics rollout if feasible → stop at first verified (≤3 rollouts)
  summarize (per family / all / common) + paired_vs_baseline → run.results
scripts/benchmark.py → docs/EVALUATION_RESULTS.md (generated)     Library → Runs → Comparisons
```
