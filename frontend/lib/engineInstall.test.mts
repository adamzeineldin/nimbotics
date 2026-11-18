// Run with `npm test` (node --test; Node strips the types). The /engine page's commands and facts (DECISIONS.md D105, D110).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  ENGINE_PORT, ENGINE_RELEASE_URL, FREE_SPACE_GB, INSTALL_COMMAND, LINUX_GL_PACKAGES, INSTALL_SCRIPT_URL, MIN_GLIBC, MIN_MACOS,
  INSTALLER_PUBLISHED, READ_FIRST_COMMANDS, START_COMMAND,
  UNINSTALL_ALL_COMMAND, UNINSTALL_COMMAND, UNINSTALL_SCRIPT_URL, engineGuide, engineSeen, installSizes,
  installerPublished, markEngineSeen, visitorPlatform, type SeenStorage,
} from "./engineInstall.ts";
import { MIN_ENGINE_API } from "./engineReach.ts";
import {
  ALL_MODELS_BYTES, DEFAULT_MODELS_BYTES, MENAGERIE_COMMIT, MENAGERIE_MODELS, licenceUrl, megabytes,
} from "./menagerieCredit.ts";

/** A file from the backend, which states the facts this page repeats. */
const backend = (path: string): string => readFileSync(new URL(`../../backend/${path}`, import.meta.url), "utf8");

interface Manifest { commit: string; models: Record<string, { files: { path: string; size: number }[] }> }
const manifest = JSON.parse(backend("app/model_manifest.json")) as Manifest;

test("every command is built from the one release address, over https only", () => {
  assert.ok(ENGINE_RELEASE_URL.startsWith("https://"));
  assert.equal(INSTALL_SCRIPT_URL, `${ENGINE_RELEASE_URL}/install.sh`);
  assert.equal(UNINSTALL_SCRIPT_URL, `${ENGINE_RELEASE_URL}/uninstall.sh`);
  assert.equal(INSTALL_COMMAND, `curl --proto '=https' --tlsv1.2 -fsSL ${INSTALL_SCRIPT_URL} | sh`);
  assert.equal(UNINSTALL_COMMAND, `curl --proto '=https' --tlsv1.2 -fsSL ${UNINSTALL_SCRIPT_URL} | sh`);
  assert.doesNotMatch(INSTALL_COMMAND + UNINSTALL_COMMAND, /@@|sudo/);
});

test("the read-first path saves the same script, shows it, then runs it", () => {
  assert.deepEqual(READ_FIRST_COMMANDS, [
    `curl --proto '=https' --tlsv1.2 -fsSL ${INSTALL_SCRIPT_URL} -o install.sh`,
    "less install.sh",
    "sh install.sh",
  ]);
});

test("the start command is the launcher's full path, so it needs no change to PATH", () => {
  assert.equal(START_COMMAND, "~/.nimbotics/bin/nimbotics-engine");
});

test("the port and the Linux package lines say what the engine itself says", () => {
  assert.match(backend("app/engine_cli.py"), new RegExp(`^ENGINE_PORT = ${ENGINE_PORT}$`, "m"));
  const gl = backend("app/engine_gl.py");
  assert.ok(gl.includes(`"${LINUX_GL_PACKAGES.debian}"`));
  assert.ok(gl.includes(`"${LINUX_GL_PACKAGES.fedora}"`));
  assert.ok(backend("app/menagerie_pin.py").includes(`MENAGERIE_COMMIT = "${MENAGERIE_COMMIT}"`));
});

test("the engine in this checkout is new enough for this site", () => {
  const api = Number(/^ENGINE_API = (\d+)$/m.exec(backend("app/engine_version.py"))?.[1]);
  assert.ok(api >= MIN_ENGINE_API, `engine api ${api}, site minimum ${MIN_ENGINE_API}`);
});

/** The installer's own source, which the page must not contradict. */
const installer = (name: string): string => readFileSync(new URL(`../../installer/${name}`, import.meta.url), "utf8");

test("removing everything, data included, uses the uninstaller's one option", () => {
  assert.equal(UNINSTALL_ALL_COMMAND, `${UNINSTALL_COMMAND.replace(/ \| sh$/, "")} | sh -s -- --delete-data`);
  assert.match(installer("uninstall.sh"), /--delete-data\) nb_delete_data=yes/);
});

test("the support list and free space are the installer's own limits", () => {
  const script = installer("install.sh.in");
  assert.match(script, new RegExp(`^\\s*nb_min_macos=${MIN_MACOS}$`, "m"));
  assert.match(script, new RegExp(`^\\s*nb_min_glibc=${MIN_GLIBC.replace(".", "\\.")}$`, "m"));
  assert.match(script, new RegExp(`^\\s*nb_need_mb=${FREE_SPACE_GB * 1024}$`, "m"));
  assert.match(script, new RegExp(`^\\s*nb_port=${ENGINE_PORT}$`, "m"));
  // The launcher it writes is the start command the page shows.
  assert.ok(script.includes('mv -f "$nb_tmp/launcher" "$nb_bin/nimbotics-engine"'));
  assert.match(script, /nb_home=\$\{NIMBOTICS_HOME:-\$HOME\/\.nimbotics\}/);
});

test("the sizes add the measured parts to the default models, and the total is rounded to ten", () => {
  const sizes = installSizes(DEFAULT_MODELS_BYTES);
  assert.deepEqual(sizes.parts, { uv: 28, python: 73, engine: 325, models: 70 });
  assert.equal(sizes.totalMb, 500);
  assert.equal(installSizes(0).totalMb, 430);
});

test("the visitor's computer is read from the platform, phones first", () => {
  const iphone = "Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148";
  const android = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 Chrome/157.0.0.0 Mobile Safari/537.36";
  assert.equal(visitorPlatform("macOS", ""), "mac");
  assert.equal(visitorPlatform("MacIntel", ""), "mac");
  assert.equal(visitorPlatform("Linux x86_64", ""), "linux");
  assert.equal(visitorPlatform("Linux", ""), "linux");
  assert.equal(visitorPlatform("Win32", ""), "windows");
  assert.equal(visitorPlatform("Windows", ""), "windows");
  assert.equal(visitorPlatform("iPhone", iphone), "phone");
  assert.equal(visitorPlatform("Linux armv8l", android), "phone");
  assert.equal(visitorPlatform("", ""), "unknown");
});

test("an iPad, which says it is a Mac, is told the engine needs a computer", () => {
  const ipadSafari = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Safari/605.1.15";
  assert.equal(visitorPlatform("MacIntel", ipadSafari, 5), "phone");
  assert.equal(visitorPlatform("MacIntel", ipadSafari, 0), "mac");
  assert.equal(visitorPlatform("MacIntel", ipadSafari), "mac");
});

/** A Map standing in for localStorage. */
function memory(): SeenStorage {
  const items = new Map<string, string>();
  return { getItem: (k) => items.get(k) ?? null, setItem: (k, v) => { items.set(k, v); } };
}

const broken: SeenStorage = {
  getItem: () => { throw new Error("SecurityError"); },
  setItem: () => { throw new Error("QuotaExceededError"); },
};

test("a browser that reached an engine once remembers it", () => {
  const storage = memory();
  assert.equal(engineSeen(storage), false);
  markEngineSeen(storage);
  assert.equal(engineSeen(storage), true);
});

test("no storage, or storage that throws, means a first visit and never an error", () => {
  assert.equal(engineSeen(null), false);
  assert.doesNotThrow(() => markEngineSeen(null));
  assert.equal(engineSeen(broken), false);
  assert.doesNotThrow(() => markEngineSeen(broken));
});

test("the credited models are exactly the pinned manifest's, at its commit", () => {
  assert.equal(MENAGERIE_COMMIT, manifest.commit);
  assert.deepEqual(MENAGERIE_MODELS.map((m) => m.dir).sort(), Object.keys(manifest.models).sort());
  for (const model of MENAGERIE_MODELS) {
    const files = manifest.models[model.dir].files;
    assert.equal(model.bytes, files.reduce((sum, f) => sum + f.size, 0), model.dir);
    assert.ok(files.some((f) => f.path === "LICENSE"), `${model.dir} ships its LICENSE`);
    assert.equal(licenceUrl(model.dir),
      `https://github.com/google-deepmind/mujoco_menagerie/blob/${manifest.commit}/${model.dir}/LICENSE`);
  }
});

test("the sizes on the page add up from the manifest", () => {
  const all = Object.values(manifest.models).flatMap((m) => m.files).reduce((sum, f) => sum + f.size, 0);
  assert.equal(ALL_MODELS_BYTES, all);
  assert.deepEqual(MENAGERIE_MODELS.filter((m) => m.default).map((m) => m.dir),
    ["franka_emika_panda", "universal_robots_ur5e"]);
  assert.equal(DEFAULT_MODELS_BYTES, MENAGERIE_MODELS.filter((m) => m.default).reduce((sum, m) => sum + m.bytes, 0));
  assert.equal(megabytes(ALL_MODELS_BYTES), 237);
  assert.equal(megabytes(DEFAULT_MODELS_BYTES), 70);
});

test("the install line is shown only once the release is published; until then nothing to run, no git clone", () => {
  // The release address answers 404 until it is published (DECISIONS.md D113). Until then the site shows a
  // placeholder while the Mac app is being built (D122): no commands at all, and nothing that clones the repo.
  assert.equal(installerPublished(undefined), false);
  assert.equal(installerPublished(""), false);
  assert.equal(installerPublished("1"), false);
  assert.equal(installerPublished("published"), true);
  assert.deepEqual(engineGuide(false), { installer: false, start: null, update: null });
  const installer = engineGuide(true);
  assert.deepEqual(installer, { installer: true, start: START_COMMAND, update: INSTALL_COMMAND });
});

test("nothing the site exports tells a visitor to clone the repository", async () => {
  const exported = Object.values(await import("./engineInstall.ts")).map((v) => JSON.stringify(v) ?? "").join(" ");
  assert.doesNotMatch(exported, /git clone|git pull|\.git\b|make engine/);
});

test("this checkout is built without the published flag unless a build says so", () => {
  assert.equal(INSTALLER_PUBLISHED, installerPublished(process.env.NEXT_PUBLIC_ENGINE_INSTALLER));
});
