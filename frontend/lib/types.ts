// Mirrors backend/app/models/*.py. Keep in sync with the Pydantic schemas.

export type Provenance = "declared" | "model" | "measured";
export type Vec3 = [number, number, number];

export interface Health {
  status: string;
  versions: { python: string; mujoco: string; numpy: string; menagerie_commit: string };
  reasoning: { mode: "offline" | "meta_configured"; model_id: string | null; label: string };
  /** Server mode and whether it simulates (D104); missing on servers from before the split. */
  mode?: "full" | "library" | "engine";
  /** render: how this server draws its videos (an engine checked it at start, D110); null where nothing simulates. */
  capabilities?: {
    simulate: boolean;
    render?: { backend: string | null; renderer: string | null; effects: boolean } | null;
  };
  /** The engine's version and API level (D110); missing on servers from before it. */
  engine?: { version: string; api: number };
}

/** Where a run or skill was simulated. "publisher_computer" was not re-run by Nimbotics (DECISIONS.md D107). */
export type ComputedOn = "this_server" | "publisher_computer";

/** What the verifier found when it re-ran a skill from an engine (DECISIONS.md D108). */
export interface Verification {
  status: "verified" | "refuted";
  reason: string;
  checked_at: string;
  simulator: string;
  measured: Record<string, number>;
}

export interface LinkStatus {
  connected: boolean;
  user_name: string | null;
  library_url: string;
  /** A connection started in the app is waiting for the person to approve it in their browser (D125). */
  pending?: boolean;
}

/** The engine's pairing: the Library page where the person approves, and the code both sides show (D125). */
export interface EnginePairing {
  pairing_id: string;
  url: string;
  code: string;
  expires_at: string;
}

/** What the Library's approval page shows about a pairing. */
export interface PairingView {
  code: string;
  expires_at: string;
  approved: boolean;
}

export interface PullResult {
  library_url: string;
  skills_added: number;
  skills_removed: number;
  runs_added: number;
  robots_added: string[];
  skipped: { skill_id: string; reason: string }[];
}

export interface ShareResult {
  library_url: string;
  shared: string[];
}

export interface ApiToken {
  token_id: string;
  name: string;
  created_at: string;
  last_used_at: string | null;
}

export interface NewToken extends ApiToken {
  token: string;
}

export interface RobotSummary {
  robot_id: string;
  display_name: string;
  short_name: string;
  dof: number;
  model_source: string;
  model_hash: string;
  tool_type: string;
  max_reach_m: number;
  fallback_model: boolean;
  snapshot_url: string;
  created_at: string;
  maker: string;
  controller: string | null;
  /** Sensors and cameras read from the robot's profile (simulated in MuJoCo, or declared in URDF). */
  instruments?: Instrument[];
  visibility: Visibility;
  /** The signed-in viewer uploaded it. */
  mine: boolean;
  /** Who made it public (their public name) and when; null while private or from before accounts. */
  published_by?: string | null;
  published_at?: string | null;
}

export interface JointInfo {
  name: string;
  joint_id: number;
  joint_type: "hinge" | "slide";
  limited: boolean;
  lower: number;
  upper: number;
}

export interface ActuatorInfo {
  name: string;
  actuator_id: number;
  joint_name: string;
  control_mode: string;
  kp: number;
  kv: number;
  ctrl_range: [number, number] | null;
  force_range: [number, number] | null;
}

export interface CapabilityEvidence {
  task_type: string;
  status: "verified_in_sim" | "measured" | "unverified";
  provenance: Provenance;
  evidence: Record<string, number | string | boolean>;
  note: string;
}

export interface WorkspaceEstimate {
  method: string;
  seed: number;
  samples_requested: number;
  samples_collision_free: number;
  rejected_self_collision: number;
  rejected_floor_or_env: number;
  rejected_below_floor: number;
  bounds_min: Vec3;
  bounds_max: Vec3;
  max_reach_m: number;
  median_reach_m: number;
  reach_reference: string;
  points: Vec3[];
}

export interface RobotPassport {
  schema_version: string;
  robot_id: string;
  display_name: string;
  short_name: string;
  model_source: string;
  model_version: string;
  model_file: string;
  model_hash: string;
  mujoco_version: string;
  fallback_model: boolean;
  joint_names: string[];
  arm_joints: JointInfo[];
  dof: number;
  actuators: ActuatorInfo[];
  end_effector: {
    site_name: string;
    parent_body: string;
    source: "model" | "added_by_nimbotics";
    offset_m: Vec3;
    home_position: Vec3;
    note: string;
  };
  base_frame: { body: string; position: Vec3; convention: string };
  tool_type: string;
  home_qpos: number[];
  workspace: WorkspaceEstimate;
  capabilities: CapabilityEvidence[];
  simulation_assumptions: string[];
  calibration_status: string;
  /** The whole robot (base, wheels, motors, instruments); null on a passport from an engine older than profiles. */
  profile?: RobotProfile | null;
  field_provenance: Record<string, Provenance>;
  created_at: string;
  compute_seconds: number;
}

export type RobotKind = "arm" | "multi_limb" | "mobile_base" | "mobile_manipulator" | "legged" | "aerial" | "other";
export type InstrumentKind = "imu" | "range" | "camera" | "joint_state" | "force_torque" | "contact" | "pose" | "gps" | "other";
export interface WheelInfo {
  joint: string; body: string; radius_m: number | null; position: Vec3; evidence: "shape" | "name";
  driven: boolean; actuator: string | null; swivel_joint: string | null; steer_joint: string | null;
  /** Free rollers round the rim (an omni or mecanum wheel). */
  rollers?: number;
}
export interface Instrument {
  kind: InstrumentKind; name: string; mounted_on: string; channels: string[]; channel_count: number;
  measures: string[]; targets: string[]; readings: number;
  /** "urdf_gazebo": only declared in the uploaded URDF; MuJoCo does not simulate it. */
  source: "model" | "urdf_gazebo"; simulated: boolean; details: Record<string, number | string>;
}
/** What kind of robot a model is and what it carries, read from the model (backend models/robot_profile.py). */
export interface RobotProfile {
  schema_version: string; kind: RobotKind; kind_reasons: string[];
  read_from: "original_model" | "prepared_model";
  base: { body: string; mobility: "fixed" | "floating" | "planar"; note: string };
  drive: "differential" | "multi_wheel" | "omni" | "steered" | "unknown" | null;
  wheels: WheelInfo[];
  /** Each lists its own joints; carried_by is the limb it hangs from (a torso's arms, a hand's fingers). */
  limbs: { tool_body: string; joints: string[]; carried_by?: string | null }[];
  actuators: { name: string; kind: "position" | "velocity" | "torque" | "other"; drives: string; transmission: string; ctrl_range: [number, number] | null }[];
  instruments: Instrument[];
  moving_joints: number; mass_kg: number; notes: string[];
}

export type RunStatus =
  | "queued" | "profiling" | "retrieving" | "checking" | "proposing" | "planning"
  | "simulating" | "selecting" | "executing" | "verifying" | "publishing"
  | "succeeded" | "failed";

export interface RunEvent {
  at: string;
  status: RunStatus;
  message: string;
  data: Record<string, unknown>;
}

export interface RunRecord {
  computed_on?: ComputedOn;
  verification?: Verification | null;
  run_id: string;
  run_type: "motion_check" | "discover" | "transfer" | "benchmark" | "real_replay";
  status: RunStatus;
  source_robot_id: string | null;
  target_robot_id: string | null;
  skill_id: string | null;
  task_seed: number;
  planner: string;
  model_used: string | null;
  simulator: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  wall_clock_seconds: number | null;
  simulated_seconds: number | null;
  collision_count: number | null;
  endpoint_error_m: number | null;
  candidate_summaries: Record<string, unknown>[];
  results: Record<string, unknown>;
  artifacts: Record<string, string>;
  events: RunEvent[];
  error: string | null;
  started_by: string | null;
  visibility: Visibility;
  /** The signed-in viewer started it. */
  mine: boolean;
  /** Who made it public (their public name) and when; null while private or from before accounts. */
  published_by?: string | null;
  published_at?: string | null;
}

export const TERMINAL: ReadonlySet<RunStatus> = new Set(["succeeded", "failed"]);

// ---- Skills (backend/app/models/skill.py)
export type RouteClass = "direct" | "over" | "near_side" | "far_side";
export type CandidateOutcome =
  | "unreachable" | "discontinuous_ik" | "collision" | "insufficient_clearance"
  | "physics_failure" | "feasible" | "verified" | "not_simulated";

export interface BoxSpec { name: string; center: Vec3; half_size: Vec3 }
export interface TaskSpec {
  scene_id: string; seed: number; start: Vec3; target: Vec3; obstacles: BoxSpec[]; description: string;
}
/** Task frame -> robot base frame. `mount`: where an uploaded arm is mounted when that is not the base origin. */
export interface Placement { translation: Vec3; yaw_rad: number; rationale: string; mount?: Vec3 | null }

export interface CandidateSummary {
  candidate_id: string;
  route_class: RouteClass;
  clearance_m: number;
  stage_reached: string;
  outcome: CandidateOutcome;
  reason: string;
  waypoints_task: Vec3[];
  joint_path_length_rad: number | null;
  ee_path_length_m: number | null;
  min_clearance_m: number | null;
  contacts: Record<string, unknown>[];
  physics: {
    endpoint_error_m: number; simulated_seconds: number; collisions: unknown[]; checks: Record<string, boolean>;
    trace_task?: Vec3[]; thumbnail?: string; video?: string; future_index?: number;
  } | null;
  cost: number | null;
  prior_rank?: number | null;
  prior_note?: string | null;
}

export interface ExperienceCapsule {
  computed_on?: ComputedOn;
  verification?: Verification | null;
  pulled_from?: string | null;
  shared_at?: string | null;
  schema_version: string;
  skill_id: string;
  version: number;
  parent_skill_id: string | null;
  lineage: string[];
  status: "verified_in_sim";
  source_robot_id: string;
  source_model_hash: string;
  task_type: string;
  goal: string;
  reference_frame: string;
  frame_convention: string;
  task: TaskSpec;
  placement: Placement;
  strategy: { route_class: RouteClass; clearance_m: number; description: string };
  waypoints_task_frame: Vec3[];
  executed_trace_task_frame: Vec3[];
  candidate_outcomes: Pick<CandidateSummary, "candidate_id" | "route_class" | "clearance_m" | "outcome" | "reason" | "cost" | "min_clearance_m">[];
  requirements: Record<string, unknown>;
  environment: Record<string, unknown>;
  provenance: Record<string, unknown>;
  validation: {
    success: boolean; collisions: number; endpoint_error_m: number; min_clearance_m: number;
    simulated_seconds: number; candidates_evaluated: number; candidates_verified: number; tolerance_m: number;
  };
  created_at: string;
  visibility: Visibility;
  /** The signed-in viewer saved it. */
  mine: boolean;
  /** Who made it public (their public name) and when; null while private or from before accounts. */
  published_by?: string | null;
  published_at?: string | null;
}

export interface SkillDetail { capsule: ExperienceCapsule; ancestors: ExperienceCapsule[]; children: ExperienceCapsule[] }

export interface CompatibilityCheck { check: string; status: "pass" | "warn" | "fail" | "info"; detail: string }
export interface Adaptation {
  transferred_from_robot: string; source_strategy: string; strategy_preserved: boolean;
  prior_rank_of_selected: number; target_dof: number;
}
export interface SearchMetrics {
  candidates_total: number; feasible: number; physics_rollouts: number; verified: number;
  order_rank_of_first_feasible: number | null; rollouts_to_first_success: number | null;
  considered_order: string[]; simulated_order: string[];
}

export type ReasoningMode = "offline" | "meta";
export type ExecuteOn = "none" | "ursim";

export interface ControllerStatusInfo {
  label: string;
  configured: boolean;
  reachable: boolean;
  ready?: boolean;
  detail: string;
  controller_version?: string;
  robot_model?: string;
  remote_control?: boolean;
  safety_mode?: number;
}

export interface ControllerSample {
  t: number;
  q_cmd: number[];
  q: number[];
  tcp: number[];
}

/** results.controller_execution on a transfer run: the verified path streamed to URSim (not a physical arm). */
export interface ControllerExecution {
  kind: "ursim";
  label: string;
  status: "succeeded" | "failed";
  error: string | null;
  controller_version: string | null;
  robot_model: string | null;
  stream_hz: number;
  path_waypoints: number;
  commanded_samples: number;
  duration_s: number | null;
  final_joint_error_rad: number | null;
  path_deviation_rad: number | null;
  tcp_vs_model_mm: number | null;
  tcp_to_target_mm: number | null;
  safety_mode_before: number | null;
  safety_mode_after: number | null;
  protective_stopped: boolean;
  checks: Record<string, boolean>;
  trace: ControllerSample[];
  notes: string[];
}
export interface ReasoningProposal {
  kind: "propose" | "revise"; provider?: string; model_id?: string | null; ranking: string[];
  rationale?: string; notes?: string[]; error?: string | null;
  calls?: { kind: string; summary: string; latency_s: number; prompt_tokens: number | null; completion_tokens: number | null }[];
}
export interface ReasoningTrace {
  provider_requested: string; model_requested?: string | null; provider_used: string; model_id: string | null; fallback_error: string | null;
  proposals: ReasoningProposal[]; revisions: number; physics_budget: number; final_order: string[]; offline_order: string[];
  model_calls: number; prompt_tokens: number | null; completion_tokens: number | null; estimated_cost_usd: number | null;
  offline_expected_selection: string | null; comparison_basis: string; changed_selection_vs_offline: boolean;
}

export interface StoryStep { run: RunRecord; capsule: ExperienceCapsule | null }
export interface DemoStory { source: StoryStep | null; target: StoryStep | null; complete: boolean; note: string }

// ---- Evaluation (backend/app/services/evaluation.py)
export type Variant = "baseline_no_sharing" | "retarget_only" | "nimbotics_offline";
export interface EvalRow {
  variant: Variant; family: string; seed: number; scene_id: string; applicable: boolean; success: boolean;
  selected: string | null; kinematic_evaluations: number; physics_rollouts: number;
  rollouts_to_first_success: number | null; endpoint_error_m: number | null; collisions_in_rollouts: number;
  sim_steps: number; wall_time_s: number; api_calls: number; source_skill: string | null;
  source_strategy: string | null; note: string;
}
export interface EvalSummary {
  scenes: number; applicable: number; successes: number; success_rate: number | null;
  median_kinematic_evaluations: number | null; median_rollouts_to_first_success: number | null;
  median_endpoint_error_m: number | null; median_wall_time_s: number | null; total_sim_steps: number;
  collisions_in_rollouts: number; api_calls: number;
}
export interface Paired {
  scenes: number; both_succeeded: number; only_variant: number; only_baseline: number; neither: number;
  fewer_kinematic_evals: number; same_kinematic_evals: number; more_kinematic_evals: number;
}
export interface BenchmarkResults {
  protocol: Record<string, unknown> & { families: string[]; dev_seeds: number[]; eval_seeds: number[]; variants: Record<Variant, string> };
  dev_library: { scene_id: string; success: boolean; strategy: string | null }[];
  rows: EvalRow[];
  summary: Record<Variant, Record<string, EvalSummary>>;
  paired?: Partial<Record<Variant, Paired>>;
}

// ---- Skill librarian (backend/app/models/library.py)
export type LibrarianMode = "offline" | "meta";
export interface SkillCollection {
  collection_id: string; title: string; scene_family: string; route_class: string;
  skill_ids: string[]; robot_ids: string[]; basis: string; model_note: string | null;
}
export interface DuplicateGroup {
  keep_skill_id: string; duplicate_skill_ids: string[]; robot_id: string; scene_id: string; strategy: string; basis: string;
}
export interface CoverageGap {
  kind: "robot_missing_family" | "skill_not_transferred"; robot_id: string; scene_family: string;
  skill_id: string | null; detail: string;
}
export interface LibrarySuggestion { action: "transfer"; source_skill_id: string; target_robot_id: string; reason: string }
export interface ModelUsage {
  model_calls: number; prompt_tokens: number | null; completion_tokens: number | null; estimated_cost_usd: number | null;
}
export interface LibraryReport {
  schema_version: string; report_id: string; created_at: string;
  provider: "offline_librarian" | "meta_muse_spark"; provider_requested: string | null; model_id: string | null;
  fallback_error: string | null; skill_count: number; robot_ids: string[];
  collections: SkillCollection[]; duplicates: DuplicateGroup[]; gaps: CoverageGap[]; suggestions: LibrarySuggestion[];
  summary: string | null; priority_rationale: string | null; usage: ModelUsage | null; notes: string[];
}

export interface RealDataSource {
  dataset_id: string;
  title: string;
  url: string;
  revision: string;
  license: string;
  citation: string;
  recorded_robot: string;
  recorded_robot_id: string;
  fps: number;
  frame: string;
  state_fields: string[];
  notes: string[];
}

export interface RealEpisodeSummary {
  episode_index: number;
  task: string;
  frames: number;
  duration_s: number;
}

export interface RealEpisode extends RealEpisodeSummary {
  source: RealDataSource;
  ee_xyz: [number, number, number][];
  gripper: number[];
}

export interface RealDatasetSummary {
  source: RealDataSource;
  selection: string;
  imported_at: string;
  episodes: RealEpisodeSummary[];
}

/** results of a real_replay run (see backend services/real_data/replay.py). */
export interface RealReplayResults {
  real_data: {
    dataset_id: string; title: string; url: string; revision: string; license: string; recorded_robot: string;
    episode_index: number; task: string; recorded_frames: number; recorded_duration_s: number; fps: number;
  };
  embodiment: string;
  recorded_path: number[][];
  simulated_path?: number[][];
  path_points: number;
  replay_joint_speed_rad_s?: number;
  path_deviation?: { max_m: number; mean_m: number; tolerance_m: number };
  checks?: Record<string, boolean>;
  controller_execution?: ControllerExecution;
}

// ---- Fleet catalog and sign-in (backend/app/api/robots.py, auth.py)
export interface CatalogEntry {
  robot_id: string; display_name: string; short_name: string; maker: string; model_source: string;
  in_fleet: boolean; default_fleet: boolean; visibility: Visibility; mine: boolean;
  published_by?: string | null; published_at?: string | null;
}

/** Private work is seen only by its owner; public work is in everyone's Library. Catalog arms are always public. */
export type Visibility = "private" | "public";
export type SharedKind = "run" | "skill" | "robot";
export interface SharedItem { kind: SharedKind; id: string; label: string }
/** A visibility change: the item, and everything that changes with it (`also`). */
export interface VisibilityPlan { item: SharedItem; visibility: Visibility; also: SharedItem[]; applied: boolean }
export type AuthProvider = "google" | "github";
/** How an account signs in: an OAuth provider, or an email and password. */
export type AccountKind = AuthProvider | "email";
export interface AuthConfig { providers: AuthProvider[]; password: boolean; required: boolean }
export interface PublicUser { user_id: string; provider: AccountKind; name: string; avatar_url: string | null }
export const PASSWORD_MIN = 8;
export const PASSWORD_MAX = 128;
export const NAME_MAX = 60;

/** An arm joins the fleet (`robot`); a model-only upload is stored (`model`). */
export interface UploadResult { robot: RobotSummary | null; model: StoredModel | null; notes: string[] }
/** An uploaded robot kept as a model only: stored and shown, but it cannot run tasks. */
export interface StoredModel {
  robot_id: string; name: string; joints: number; bodies: number; notes: string[]; snapshot_url: string;
  /** Null on a model stored before profiles existed. */
  profile?: RobotProfile | null;
  created_at: string; uploaded_by: string | null; visibility: Visibility; mine: boolean;
  published_by?: string | null; published_at?: string | null;
}
/** One limb that could be the arm; send `tool` back to pick it. */
export interface ArmOption { tool: string; joints: number }

export interface ScoutPick { skill_id: string; source_robot_id: string; route: string; why: string }
export interface ScoutPlan {
  goal: string; robot_id: string; task_family: string; task_title: string; task_why: string;
  picks: ScoutPick[]; teacher_robot_id: string | null; teacher_why: string | null; summary: string | null;
  provider: "offline_scout" | "meta_muse_spark"; provider_requested: string; model_id: string | null;
  usage: { model_calls: number; prompt_tokens: number | null; completion_tokens: number | null; estimated_cost_usd: number | null } | null;
  fallback_error: string | null; notes: string[]; created_at: string;
  /** How well the chosen existing task type fits; only "none" (or the user saying so) leads to designing a new one. */
  match: "confident" | "unsure" | "none";
  alternatives: { task_family: string; task_title: string }[];
  question: string | null;
}

// ---- The librarian check (backend models/learning.py): what the library holds before anything learns.
export type LearningCase = "known" | "adapt" | "learn";
export interface SkillMetrics {
  skill_id: string; robot_id: string; run_id: string | null; scene_id: string; route: string;
  execution_s: number; path_length_m: number; endpoint_error_m: number; min_clearance_m: number; collisions: number;
  learned_from: string | null;
}
export interface LearningCheck {
  robot_id: string; task_family: string; task_title: string; case: LearningCase; reason: string;
  existing: SkillMetrics | null; sources: SkillMetrics[]; improve_sources: SkillMetrics[]; already_tried: string[];
  requested_robot_id: string | null; requested_note: string | null; provider: "librarian_rules";
}
export interface ImprovementVerdict {
  existing: SkillMetrics; candidate: SkillMetrics | null; better: boolean; reasons: string[];
  kept_skill_id: string; published_skill_id: string | null; basis: string;
}

/** A task type designed from a description (backend models/task_design.py). Only a layout: physics decides the rest. */
export interface TaskDesign {
  family: string; title: string; summary: string; goal: string;
  layout: { start: Vec3; target: Vec3; obstacles: BoxSpec[] };
  limitation: string; checks: string[];
  provider: "offline_designer" | "meta_muse_spark"; provider_requested: string; model_id: string | null;
  usage: ModelUsage | null; fallback_error: string | null; notes: string[];
  created_by: string | null; created_at: string;
}
export interface DesignResult { design: TaskDesign; example: TaskSpec; reused: boolean }

// ---- Blog (backend/app/models/blog.py)
export interface BlogPostInput { title: string; body: string }
export interface BlogPostSummary {
  post_id: string; title: string; excerpt: string;
  /** "<provider>:<id>" of the writer, or "guest" when sign-in is off on the server. */
  author_id: string; author_name: string; author_avatar: string | null;
  created_at: string; updated_at: string;
}
export interface BlogPost extends Omit<BlogPostSummary, "excerpt"> { body: string }
export const BLOG_TITLE_MAX = 120;
export const BLOG_BODY_MAX = 20_000;
export const BLOG_GUEST_ID = "guest";

/** Nimbotics Cloud subscription, as the site reports it (DECISIONS.md D117). `enabled` false: the cloud is free here. */
export interface PlanPrice {
  unit_amount: number | null;
  currency: string;
  interval: string | null;
}

export interface BillingStatus {
  enabled: boolean;
  test_mode: boolean;
  signed_in: boolean;
  cloud_access: boolean;
  status: string | null;
  current_period_end: string | null;
  cancel_at_period_end: boolean;
  can_manage: boolean;
  price: PlanPrice | null;
}

export interface RedirectLink {
  url: string;
}
