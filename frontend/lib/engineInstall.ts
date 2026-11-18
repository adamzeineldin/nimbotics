// How a visitor installs, starts, updates and removes the engine: the commands and facts on /engine and in the
// Lab (DECISIONS.md D110). No imports, so `node --test` can load it without the Next toolchain.

/**
 * Where the installer scripts are published. This release does not exist yet: it is made after the hackathon, and
 * this address is the only place the site names it. Change it here and every command on the site follows.
 */
export const ENGINE_RELEASE_URL = "https://github.com/adamzeineldin/nimbotics/releases/latest/download";

/**
 * True only for a site built with NEXT_PUBLIC_ENGINE_INSTALLER=published. Until the release above exists its address
 * answers 404, so every install, update and "read the installer" line would fail; a site built without the flag shows
 * the source steps instead (DECISIONS.md D113). Set it only in a build made after the release is published.
 */
export function installerPublished(flag: string | undefined): boolean {
  return flag === "published";
}
// Spelled out in full: Next.js replaces this exact expression with the build's value.
export const INSTALLER_PUBLISHED = installerPublished(process.env.NEXT_PUBLIC_ENGINE_INSTALLER);
export const INSTALL_SCRIPT_URL = `${ENGINE_RELEASE_URL}/install.sh`;
export const UNINSTALL_SCRIPT_URL = `${ENGINE_RELEASE_URL}/uninstall.sh`;

// https only, and TLS 1.2 or newer, so curl never follows a redirect to a plain http address.
const CURL = "curl --proto '=https' --tlsv1.2 -fsSL";

export const INSTALL_COMMAND = `${CURL} ${INSTALL_SCRIPT_URL} | sh`;
export const UNINSTALL_COMMAND = `${CURL} ${UNINSTALL_SCRIPT_URL} | sh`;
/** The same, also deleting runs, videos, robots, the log and settings (installer/uninstall.sh --delete-data). */
export const UNINSTALL_ALL_COMMAND = `${CURL} ${UNINSTALL_SCRIPT_URL} | sh -s -- --delete-data`;
/** The same install, saved and read before it runs. */
export const READ_FIRST_COMMANDS: readonly string[] = [
  `${CURL} ${INSTALL_SCRIPT_URL} -o install.sh`,
  "less install.sh",
  "sh install.sh",
];

/** The engine's default port (backend/app/engine_cli.py). The Lab's own address is ENGINE_BASE in lib/api.ts. */
export const ENGINE_PORT = 17860;

const REPO_URL = "https://github.com/adamzeineldin/nimbotics.git";

/** Running it from the source code (DECISIONS.md D106): the only way until the installer is published. */
export const SOURCE_STEPS: readonly { what: string; command: string }[] = [
  { what: "Get the code (needs git and Python 3.11 or newer)", command: `git clone ${REPO_URL} && cd nimbotics` },
  { what: "Install the engine and the robot models (a few minutes, once)", command: "make backend-deps models PYTHON=python3" },
  { what: "Start it, and leave it running while you use the Lab", command: "make engine" },
];
/** Starting a source copy again later, from the folder the clone made. */
export const SOURCE_START_COMMAND = "cd nimbotics && make engine";
/** Updating a source copy: the newest code, then its packages and models. */
export const SOURCE_UPDATE_COMMAND = "cd nimbotics && git pull && make backend-deps models PYTHON=python3";

/** Everything the engine keeps, in the visitor's home folder. */
export const ENGINE_HOME = "~/.nimbotics";
/** The launcher the installer writes. Its full path works without any change to the shell's PATH. */
export const START_COMMAND = `${ENGINE_HOME}/bin/nimbotics-engine`;

/** Debian and Ubuntu desktops may have no curl; the first command then fails before the installer runs. */
export const CURL_INSTALL = { debian: "sudo apt-get install -y curl", fedora: "sudo dnf install -y curl" } as const;

/** What the engine asks for on Linux with no OpenGL libraries (backend/app/engine_gl.py). */
export const LINUX_GL_PACKAGES = {
  debian: "sudo apt-get install -y libegl1 libgl1",
  fedora: "sudo dnf install -y mesa-libEGL mesa-libGL mesa-dri-drivers",
} as const;

/** The oldest systems the installer accepts (installer/install.sh.in refuses older ones before downloading). */
export const MIN_MACOS = 12;
export const MIN_GLIBC = "2.28";

/**
 * Space on disk in KiB (`du -sk`), measured on 2026-11-07 on an Apple Silicon Mac after a real run of the installer
 * (a test build of this branch's release, `--no-start`, into an empty home): uv 0.13.6, Python 3.13.18, and the
 * engine's folder with every locked package (uv reported 45 installed), bytecode compiled. Linux packages are larger.
 */
export const MEASURED_DISK_KIB = { uv: 27_020, python: 71_016, engine: 317_848 } as const;
/** The installer refuses to start with less free than this (nb_need_mb), because uv's download cache is still there. */
export const FREE_SPACE_GB = 1;

const BYTES_PER_KIB = 1024;
const BYTES_PER_MB = 1_000_000;
// The total adds four measured parts, so it is shown to the nearest ten.
const TOTAL_ROUNDING_MB = 10;

export interface InstallSizes {
  /** Whole megabytes (1,000,000 bytes) for each part. */
  parts: { uv: number; python: number; engine: number; models: number };
  totalMb: number;
}

/** What one install takes on disk by the first start, given the bytes of the robot models it downloads then. */
export function installSizes(defaultModelsBytes: number): InstallSizes {
  const bytes = {
    uv: MEASURED_DISK_KIB.uv * BYTES_PER_KIB,
    python: MEASURED_DISK_KIB.python * BYTES_PER_KIB,
    engine: MEASURED_DISK_KIB.engine * BYTES_PER_KIB,
    models: defaultModelsBytes,
  };
  const mb = (b: number) => Math.round(b / BYTES_PER_MB);
  const total = bytes.uv + bytes.python + bytes.engine + bytes.models;
  return {
    parts: { uv: mb(bytes.uv), python: mb(bytes.python), engine: mb(bytes.engine), models: mb(bytes.models) },
    totalMb: Math.round(total / BYTES_PER_MB / TOTAL_ROUNDING_MB) * TOTAL_ROUNDING_MB,
  };
}

export type VisitorPlatform = "mac" | "linux" | "windows" | "phone" | "unknown";

/**
 * From navigator.userAgentData.platform (or navigator.platform), the user agent and navigator.maxTouchPoints.
 * Phones and tablets first: Android says Linux, and an iPad says it is a Mac but has a touch screen.
 */
export function visitorPlatform(platform: string, userAgent: string, touchPoints = 0): VisitorPlatform {
  if (/iPhone|iPod|Android|Mobile/.test(userAgent) || /iPhone|iPod/.test(platform)) return "phone";
  if (/^Mac/i.test(platform)) return touchPoints > 1 ? "phone" : "mac";
  if (/^Win/i.test(platform)) return "windows";
  if (/^Linux/i.test(platform)) return "linux";
  return "unknown";
}

/** The parts of localStorage used here, so a test can pass its own. */
export interface SeenStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

const SEEN_KEY = "nimbotics.engine.seen";

/**
 * True once this browser has reached an engine: the Lab then shows the one start line before the install steps.
 * Storage may be missing or throw (private windows, blocked site data); that only means a first visit.
 */
export function engineSeen(storage: SeenStorage | null): boolean {
  try {
    return storage?.getItem(SEEN_KEY) === "1";
  } catch {
    return false;
  }
}

export function markEngineSeen(storage: SeenStorage | null): void {
  try {
    storage?.setItem(SEEN_KEY, "1");
  } catch {
    // Only a convenience: the next visit shows the install steps first, which still work.
  }
}

/** The commands a visitor is given, by whether the installer is published. */
export interface EngineGuide {
  /** True: the one-line installer. False: the source steps. */
  installer: boolean;
  /** Starts an engine already set up this way. */
  start: string;
  /** Brings it up to date. */
  update: string;
}

export function engineGuide(published: boolean): EngineGuide {
  return published
    ? { installer: true, start: START_COMMAND, update: INSTALL_COMMAND }
    : { installer: false, start: SOURCE_START_COMMAND, update: SOURCE_UPDATE_COMMAND };
}

/** The guide for this build of the site. */
export const ENGINE_GUIDE = engineGuide(INSTALLER_PUBLISHED);
