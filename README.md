# Nimbotics: shared skills for robot arms

Nimbotics lets one robot arm learn a skill in simulation and another arm, with a different body, reuse it. A
Franka Panda finds a verified route around an obstacle and publishes it as an **Experience Capsule** (task-frame
geometry and what worked, never joint angles). A UR5e, or any other arm in the fleet, picks it up, re-solves the
task with its own kinematics, checks candidates in MuJoCo, and publishes its adaptation with lineage back to the
original.

Every result is **simulation-verified** in MuJoCo. None of it is physical-world proof.

![Transfer Lab](assets/screenshots/03-transfer-lab.png)

## How it is split

| Part | What it does | Who pays |
|---|---|---|
| **Engine** (`nimbotics-engine`) | Runs on your computer. Does every simulation, keeps your runs local, and answers the website on `localhost:17860`. | Free |
| **Library** (the hosted site) | Lists the shared skills and robots, handles sign-in and the blog, takes skills shared from engines. It never simulates. | Browsing is free |
| **Nimbotics Cloud** | A monthly Stripe subscription for pulling Library skills into an engine and sharing to the Library. Off unless `NIMBOTICS_BILLING=stripe`. | Paid |

> **Where this is going (D125, 2026-11-20).** The Lab moves inside the Mac app, next to the engine, and the hosted
> site keeps only the website and the Library database. The table above describes what is built today, where the
> site still serves the Lab page. The move is decided and not built yet.

One FastAPI backend runs in one of three modes (`NIMBOTICS_MODE`, see [backend/app/modes.py](backend/app/modes.py)):
`full` (one server does everything; the default and what local dev uses), `library` and `engine`. The reasons are in
[DECISIONS.md](DECISIONS.md) D104 to D118.

> **Status (2026-11-17).** The split, the engine installer, the verifier and the cloud subscription are built and
> tested on the branch `feat/local-engine-split`, and none of it is deployed. The live site at nimbotics.net still
> runs the older all-in-one `full` build. No engine release has been published yet, and billing has no Stripe keys.
> Day-by-day detail is in [PROGRESS.md](PROGRESS.md).

## What works

- **Robots.** Ten catalog arms from [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie) at a
  pinned commit (Panda, FR3, UR5e, UR10e, iiwa 14, xArm 7, Lite 6, Gen3, Sawyer, Z1), plus uploaded MJCF robots. Joints,
  actuators and the end-effector are read from the loaded model; only `robot_catalog.py` holds declared facts.
- **Robot Passports.** Per-robot facts, a sampled workspace and IK probes, with every field tagged `model`,
  `measured` or `declared`.
- **Skill discovery.** A route search over templates on six task types (walls, a roof, a fence, a shelf, posts),
  with IK, collision screening, clearance checks and physics rollouts. The verified winner becomes a capsule.
- **Cross-robot transfer.** The target arm re-places the task in its own frame, orders candidates by the source's
  experience, solves its own IK, verifies in MuJoCo and publishes an adaptation.
- **Reasoning.** An offline planner by default, or Meta Muse Spark with `MODEL_API_KEY`. Each run records which
  provider was used, its calls, tokens, cost, and whether it changed the choice. Offline runs are labelled as such.
- **Verifier.** `make verify` re-runs public skills on an engine and posts a verdict to the Library (D108).
- **Extras.** Optional URSim controller execution for the UR5e ([backend/ur_bridge](backend/ur_bridge/README.md)),
  replays of 8 real Panda episodes from DROID, and a held-out benchmark ([docs/EVALUATION.md](docs/EVALUATION.md)).
- **Website.** Next.js 16: Library, Lab, Blog, How it works, the /engine install page, and a presentation mode at
  `/present`.

**Measured result:** on 20 held-out scenes, shared experience matched a from-scratch search on success (17/20 each),
cut search effort on 11 scenes and raised it on 6 (negative transfer). Plain retargeting solved 10/20.

## Quick start (from source)

Requirements: macOS or Linux, Python 3.11+ (tested 3.13; `PYTHON=python3.11 make setup` to pick another), Node 20+
(tested 24), git, and network access for the first setup.

```bash
make setup     # venv + backend deps, pinned Menagerie models, frontend deps
make dev       # full mode: backend http://127.0.0.1:8000 + frontend http://localhost:3000
```

Copy `.env.example` to `.env` to configure. With nothing set you get the offline planner, no sign-in, SQLite and local
folders.

To run only the engine for a hosted Library site:

```bash
make engine    # nimbotics-engine on 127.0.0.1:17860, using this checkout's models
```

### Other commands

| Command | What it does |
|---|---|
| `make test` | backend unit, integration and API tests |
| `make smoke` | loads every catalog arm, jogs a joint, runs an IK reach, renders MP4s |
| `make discover` / `make transfer` | headless discovery (Panda, seed 42) and transfer (seed 7, Panda to UR5e) |
| `make benchmark` | the held-out evaluation; writes `docs/EVALUATION_RESULTS.md` from the stored run |
| `make verify` | re-run public skills and post verdicts (needs `NIMBOTICS_VERIFIER_KEY`) |
| `make e2e` | Playwright tests of the full site on an isolated stack (ports 8011/3011, temp DB) |
| `make e2e-split` | Playwright tests of a library-mode site beside a real engine |
| `make installer-test` | the installer's own tests (fake uv and Python; downloads nothing) |
| `make release-local OUT=<dir>` | build an engine release into a new folder outside the repo; publishes nothing |
| `make lint` / `make build` | frontend lint and production build |
| `make ursim-up` / `make ursim-down` | URSim and the `ur_rtde` bridge in Docker |
| `make demo-check`, `make demo-seed`, `make demo` | the recording setup in [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) |

## Layout

```
backend/app/api         HTTP routes: robots, runs, skills, transfers, library, sharing, link, imports, cloud,
                        billing, verifications, auth, blog, controller, real_data, engine_page, health
backend/app/services    simulation core (scene, robot_adapter, kinematics, simulation, render, jobs),
                        skills (route_planner, candidate_search, skill_discovery, transfer, imagination, capsules),
                        registry and storage, reasoning/, librarian/, billing/, auth/, controller/, real_data/
backend/app/modes.py    full | library | engine
backend/app/engine_cli.py, verifier_cli.py   the nimbotics-engine and verify commands
backend/scripts         fetch_models.sh, smoke_sim.py, discover_skill.py, transfer_demo.py, benchmark.py, seed_demo.py
backend/ur_bridge       ur_rtde HTTP bridge + URSim compose file
backend/tests           pytest suite
installer/              install.sh / install.ps1 templates, uninstallers, release builder and their tests
frontend/               Next.js 16 App Router + Tailwind 4; e2e/, e2e-split/, e2e-installed/ hold Playwright tests
deploy/                 the cloud image and server scripts (deploy/README.md)
docs/                   architecture, evaluation, demo script, known limitations
demo_video/             scripts and audio for the hackathon demo video
design_handoff_nimbotics_ui/   the original UI design handoff
```

## Docs

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): how the pieces fit, and the pipelines step by step
- [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md): what this does not do
- [docs/EVALUATION.md](docs/EVALUATION.md) and [EVALUATION_RESULTS.md](docs/EVALUATION_RESULTS.md): protocol and numbers
- [deploy/README.md](deploy/README.md): hosting, sign-in, the installer release, and turning on billing
- [PROGRESS.md](PROGRESS.md) and [DECISIONS.md](DECISIONS.md): what was built when, and why

## Attribution

Robot models come from [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie), each under its own
license in its model directory. They are fetched at a pinned commit and not redistributed in this repository. Real
robot episodes come from the [DROID](https://droid-dataset.github.io/) dataset (MIT).
