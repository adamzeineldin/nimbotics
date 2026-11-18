# Known limitations (current)

- Simulation only (MuJoCo 3.17.0). No claims about real-robot safety, payload, friction or calibration.
- Panda TCP site is declared by Nimbotics (model has none); UR5e uses a bare flange site. Most results and the
  benchmark are on Panda and UR5e; the other catalog arms are less tested.
- IK is position-only; end-effector orientation is unconstrained.
- Workspace estimates are Monte-Carlo samples (3000, seeded), not exact reachability.
- Motion check is a single-robot capability test without obstacles; it is not a skill.
- Gravity compensation uses MuJoCo's bias forces (perfect model knowledge), which a real controller would not have.
- Skill discovery searches a fixed set of route templates (4 classes × 3 clearances), not a general motion planner.
- `wall_reach_v1` is easy: `over` routes were feasible on every seed tried for both robots.
- Placement yaw is not supported for box obstacles yet; all placements are pure translations.
- The side-view route diagram is a 2D projection; side routes appear to cross the wall there (captioned).
- Transfer ordering is a hand-designed prior over route classes; it is not learned.
- Both robots use the same placement; transfer across very different workspaces is untested.
- Meta Muse Spark is tested against mocked HTTP responses; live use so far is a handful of runs (see PROGRESS.md).
- URSim controller execution is controller software on an idealized arm: no payload, no real dynamics, and no
  obstacle (the wall exists only in MuJoCo). The `moveJ` approach to the path start is not collision-checked.
  Nothing has run on a physical arm.
- URSim settings (remote control, safety confirmation) are set by hand in the pendant locally; the cloud image clicks
  them with xdotool at fixed pixel positions for URSim 5.26, which a different URSim version could break.
- Real data: only DROID end-effector positions are used (no orientation, gripper or scene objects); episodes that
  go below the robot base plane are excluded because the simulated robots stand on the floor. The DROID end-effector
  point and Nimbotics' Panda TCP site may not be the identical point on the gripper.
- UR5e replays of real Panda paths pass the 10 mm limit on 2 of 8 episodes; the rest stay within 10–14 mm.
- A server without `DATABASE_URL` and `NIMBOTICS_S3_*` keeps runs in its container, so they are lost when the
  container is recreated. Postgres and an S3 bucket (D95) keep them.
- The model ranks a fixed set of 10 template hypotheses; it cannot invent new routes or parameters.
- "Offline would select" may be a kinematic estimate when the offline choice was not simulated (labelled).
- On wall_reach_v1 the offline prior already succeeds on the first future, so there is little room for a model to help.
- Evaluation: shared experience did not raise success over a from-scratch search; it reduced search effort on
  11/17 scenes and increased it on 6 (negative transfer on wall_roof_v1). n=20 held-out scenes, no CIs.
- Side routes are often infeasible because IK is position-only with a posture bias toward the start pose.

## Engine, Library and billing

- The library/engine split, the installer and billing are on a branch and not deployed; the live site is a `full` build.
- No engine release has been published, so the one-line installer is hidden (`NEXT_PUBLIC_ENGINE_INSTALLER`).
- The Mac app (`make mac-app`, D122) is built locally only and not offered on the site; the site shows a "coming soon"
  placeholder instead of any install steps. The app is signed ad hoc (no Developer ID, not notarized), so another Mac
  must allow it once under System Settings > Privacy & Security. Apple silicon only; it has run on macOS 26 only.
- The app downloads the default robot models on first start, as the CLI does (D109), so a first start needs the network.
- The installer has been run on macOS 26 arm64 and in Linux containers only. Nothing has run on Windows (install.ps1 is
  checked for parsing only), on an Intel Mac, or on a Linux desktop with a GPU.
- Billing has been tested against a fake Stripe only: no real Checkout, webhook or Customer Portal session yet.
- The verifier re-runs a skill in the same simulator that produced it; agreement shows the claim reproduces, not that it
  holds on a physical robot.
