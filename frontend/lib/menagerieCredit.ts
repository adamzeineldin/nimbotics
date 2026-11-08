// The robot models an engine downloads, credited with their licences (DECISIONS.md D109). No imports, so
// `node --test` can load it. lib/engineInstall.test.mts checks every number here against backend/app/model_manifest.json.

/** The MuJoCo Menagerie commit the engine is pinned to (backend/app/menagerie_pin.py). */
export const MENAGERIE_COMMIT = "f3b6013629c7b94f8ee93fd977b161fa8350f9bc";
const MENAGERIE_REPO = "https://github.com/google-deepmind/mujoco_menagerie";
export const MENAGERIE_URL = `${MENAGERIE_REPO}/tree/${MENAGERIE_COMMIT}`;

const BYTES_PER_MB = 1_000_000;

export interface MenagerieModel {
  /** The model's folder in Menagerie. */
  dir: string;
  name: string;
  /** Read from the folder's own LICENSE file at the pinned commit. */
  licence: "Apache-2.0" | "BSD-3-Clause";
  /** On disk, the sum of the manifest's file sizes. */
  bytes: number;
  /** Downloaded when the engine first starts (the catalog's default fleet); the rest when a robot is added. */
  default: boolean;
}

export const MENAGERIE_MODELS: readonly MenagerieModel[] = [
  { dir: "franka_emika_panda", name: "Franka Emika Panda", licence: "Apache-2.0", bytes: 36_560_926, default: true },
  { dir: "universal_robots_ur5e", name: "Universal Robots UR5e", licence: "BSD-3-Clause", bytes: 32_950_756, default: true },
  { dir: "universal_robots_ur10e", name: "Universal Robots UR10e", licence: "BSD-3-Clause", bytes: 35_303_668, default: false },
  { dir: "kuka_iiwa_14", name: "KUKA LBR iiwa 14", licence: "BSD-3-Clause", bytes: 7_155_778, default: false },
  { dir: "ufactory_xarm7", name: "UFACTORY xArm 7", licence: "BSD-3-Clause", bytes: 6_260_600, default: false },
  { dir: "ufactory_lite6", name: "UFACTORY Lite 6", licence: "BSD-3-Clause", bytes: 6_936_959, default: false },
  { dir: "franka_fr3", name: "Franka Research 3", licence: "Apache-2.0", bytes: 59_218_073, default: false },
  { dir: "kinova_gen3", name: "Kinova Gen3", licence: "BSD-3-Clause", bytes: 7_400_523, default: false },
  { dir: "rethink_robotics_sawyer", name: "Rethink Robotics Sawyer", licence: "Apache-2.0", bytes: 31_990_736, default: false },
  { dir: "unitree_z1", name: "Unitree Z1", licence: "BSD-3-Clause", bytes: 13_549_149, default: false },
];

function totalBytes(models: readonly MenagerieModel[]): number {
  return models.reduce((sum, m) => sum + m.bytes, 0);
}

export const ALL_MODELS_BYTES = totalBytes(MENAGERIE_MODELS);
export const DEFAULT_MODELS_BYTES = totalBytes(MENAGERIE_MODELS.filter((m) => m.default));

/** Whole megabytes (1,000,000 bytes), as the page shows them. */
export function megabytes(bytes: number): number {
  return Math.round(bytes / BYTES_PER_MB);
}

/** The model's own licence file, at the commit the engine downloads. */
export function licenceUrl(dir: string): string {
  return `${MENAGERIE_REPO}/blob/${MENAGERIE_COMMIT}/${dir}/LICENSE`;
}
