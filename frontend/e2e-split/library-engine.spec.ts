import { spawnSync } from "node:child_process";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { INSTALL_COMMAND, START_COMMAND, UNINSTALL_ALL_COMMAND, UNINSTALL_COMMAND, installSizes } from "../lib/engineInstall";
import { DEFAULT_MODELS_BYTES, MENAGERIE_MODELS } from "../lib/menagerieCredit";

const SITE = "http://127.0.0.1:8012";
const ENGINE = "http://127.0.0.1:7862";

interface Named { robot_id: string; short_name: string }

async function robotIds(request: APIRequestContext, base: string): Promise<string[]> {
  const robots = (await (await request.get(`${base}/api/robots`)).json()) as Named[];
  return robots.map((r) => r.robot_id);
}

async function skillCount(request: APIRequestContext, base: string): Promise<number> {
  return ((await (await request.get(`${base}/api/skills`)).json()) as unknown[]).length;
}

async function fileEntries(request: APIRequestContext, run: { artifacts: Record<string, string> }): Promise<Record<string, Buffer>> {
  const entries: Record<string, Buffer> = {};
  for (const link of Object.values(run.artifacts)) {
    entries[`files/${link.split("/").pop()}`] = await (await request.get(`${ENGINE}${link}`)).body();
  }
  return entries;
}

/** A zip with no compression, enough to act as a sender who is not our engine. */
function zipStored(files: Record<string, string | Buffer>): Buffer {
  const crcTable = Array.from({ length: 256 }, (_, n) => {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    return c >>> 0;
  });
  const crc32 = (data: Buffer) => {
    let c = 0xffffffff;
    for (const byte of data) c = crcTable[(c ^ byte) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  };
  const locals: Buffer[] = [];
  const centrals: Buffer[] = [];
  let offset = 0;
  for (const [name, content] of Object.entries(files)) {
    const data = Buffer.from(content);
    const nameBytes = Buffer.from(name);
    const crc = crc32(data);
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0); local.writeUInt16LE(20, 4); local.writeUInt32LE(crc, 14);
    local.writeUInt32LE(data.length, 18); local.writeUInt32LE(data.length, 22); local.writeUInt16LE(nameBytes.length, 26);
    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0); central.writeUInt16LE(20, 4); central.writeUInt16LE(20, 6); central.writeUInt32LE(crc, 16);
    central.writeUInt32LE(data.length, 20); central.writeUInt32LE(data.length, 24); central.writeUInt16LE(nameBytes.length, 28);
    central.writeUInt32LE(offset, 42);
    locals.push(local, nameBytes, data);
    centrals.push(central, nameBytes);
    offset += local.length + nameBytes.length + data.length;
  }
  const directory = Buffer.concat(centrals);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0); end.writeUInt16LE(Object.keys(files).length, 8); end.writeUInt16LE(Object.keys(files).length, 10);
  end.writeUInt32LE(directory.length, 12); end.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, directory, end]);
}

/** The real verifier command, against the real site. */
function runVerifier(): string {
  const done = spawnSync(".venv/bin/python", ["-m", "app.verifier_cli", "--library", SITE, "--limit", "20"], {
    cwd: "../backend", encoding: "utf8", timeout: 180_000,
    env: { ...process.env, NIMBOTICS_VERIFIER_KEY: "e2e-split-verifier-key", MODEL_API_KEY: "" },
  });
  expect(done.status, done.stderr).toBe(0);
  return done.stdout;
}

/** A skill on the engine not yet sent anywhere, for proving a revoked connection is refused. */
async function learnedAgain(request: APIRequestContext): Promise<string> {
  const skills = (await (await request.get(`${ENGINE}/api/skills`)).json()) as { skill_id: string; pulled_from: string | null; shared_at: string | null; parent_skill_id: string | null }[];
  const unsent = skills.find((s) => !s.pulled_from && !s.shared_at && !s.parent_skill_id);
  if (!unsent) throw new Error("The earlier tests should have left an unshared skill on the engine");
  return unsent.skill_id;
}

/** Learn on one exact layout: new layouts are random, and an honest search can fail on some of them. */
async function learnOnLayout(page: Page, robot: string, layout: number): Promise<void> {
  await page.locator("summary", { hasText: "Repeat an exact layout" }).click();
  await page.getByRole("checkbox", { name: "Use an exact layout number" }).check();
  await page.getByRole("spinbutton", { name: "Layout number" }).fill(String(layout));
  await page.getByRole("button", { name: `Let the ${robot} learn it` }).click();
}

/** Every request this page sends to the engine, so a test can prove browsing never reaches for it. */
function engineRequests(page: Page): string[] {
  const seen: string[] = [];
  page.on("request", (r) => { if (r.url().startsWith(ENGINE)) seen.push(r.url()); });
  return seen;
}

// One site and one engine: the story builds up across tests in order.
test.describe.configure({ mode: "serial" });

test("the site is a library and the engine simulates", async ({ request }) => {
  const site = await (await request.get(`${SITE}/api/health`)).json();
  const engine = await (await request.get(`${ENGINE}/api/health`)).json();
  expect(site).toMatchObject({ mode: "library", capabilities: { simulate: false } });
  expect(engine).toMatchObject({ mode: "engine", capabilities: { simulate: true } });
});

test("browsing the Library never contacts the engine", async ({ page }) => {
  const seen = engineRequests(page);
  await page.goto("/library?view=robots&open=ur5e_01");
  await expect(page.getByRole("heading", { name: "Universal Robots UR5e" })).toBeVisible();
  await page.locator("summary", { hasText: "Technical sheet" }).click();
  await expect(page.getByRole("button", { name: "Run on my computer" })).toBeVisible();
  await page.goto("/present");
  await expect(page.getByText(/^REPLAY · recorded/)).toBeVisible();
  expect(seen).toEqual([]);
});

test("with no engine the Lab shows how to start one, then finds it without a reload", async ({ page }) => {
  await page.route(`${ENGINE}/api/health`, (route) => route.abort());
  await page.goto("/lab");
  await expect(page.getByRole("heading", { name: "Start the Nimbotics engine" })).toBeVisible();
  await expect(page.getByLabel("Install command")).toHaveText(INSTALL_COMMAND);
  await page.unroute(`${ENGINE}/api/health`);
  await expect(page.getByText("on your computer")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Start the Nimbotics engine" })).toBeHidden();
});

test("a browser that has used an engine is shown the one start line first", async ({ page }) => {
  await page.goto("/lab");
  await expect(page.getByText("on your computer")).toBeVisible();
  await page.route(`${ENGINE}/api/health`, (route) => route.abort());
  await page.reload();
  await expect(page.getByRole("heading", { name: "Start the Nimbotics engine" })).toBeVisible();
  // The install steps, which end with the same start line, wait closed underneath.
  await expect(page.getByLabel("Start command").first()).toHaveText(START_COMMAND);
  await expect(page.getByLabel("Install command")).toBeHidden();
  await page.getByText("Not installed on this computer?").click();
  await expect(page.getByLabel("Install command")).toHaveText(INSTALL_COMMAND);
});

/** Answer the engine's health check with `body`, as another program, or an older engine, on its port would. */
async function answerHealth(page: Page, body: unknown): Promise<void> {
  await page.route(`${ENGINE}/api/health`, (route) => route.fulfill({
    status: 200, contentType: "application/json", headers: { "access-control-allow-origin": "*" }, body: JSON.stringify(body),
  }));
}

test("something else on the engine's port is named as such, not as a missing engine", async ({ page }) => {
  await answerHealth(page, { status: "ok" });
  await page.goto("/lab");
  await expect(page.getByRole("heading", { name: "Something else is using the engine's port" })).toBeVisible();
  await expect(page.getByText(/answers on port 7862/)).toBeVisible();
});

test("an engine older than the site is asked to update, with the install line", async ({ page }) => {
  await answerHealth(page, { mode: "engine", capabilities: { simulate: true } });
  await page.goto("/lab");
  await expect(page.getByRole("heading", { name: "Update your engine" })).toBeVisible();
  await expect(page.getByLabel("Install command")).toHaveText(INSTALL_COMMAND);
  await page.unroute(`${ENGINE}/api/health`);
  await expect(page.getByText("on your computer")).toBeVisible();
});

test("a health check that never answers is named as such, not as a missing engine", async ({ page }) => {
  // Never fulfilled: the Lab's own time limit ends it. This site is on this computer, so no browser prompt is involved.
  await page.route(`${ENGINE}/api/health`, () => {});
  await page.goto("/lab");
  await expect(page.getByRole("heading", { name: "The engine is not answering" })).toBeVisible();
  await expect(page.getByText(/Something on port 7862 took too long/)).toBeVisible();
  await page.unroute(`${ENGINE}/api/health`);
  await expect(page.getByText("on your computer")).toBeVisible();
});

test("/engine gives the install line, how to start, update and remove it, and each model's licence", async ({ page }) => {
  await page.goto("/engine");
  await expect(page.getByLabel("Install command").first()).toHaveText(INSTALL_COMMAND);
  await expect(page.getByLabel("Start command").first()).toHaveText(START_COMMAND);
  await expect(page.getByLabel("Uninstall command")).toHaveText(UNINSTALL_COMMAND);
  await expect(page.getByLabel("Uninstall everything command")).toHaveText(UNINSTALL_ALL_COMMAND);
  await expect(page.getByText(/stops when you close it or restart the computer/)).toBeVisible();
  await expect(page.getByText(`About ${installSizes(DEFAULT_MODELS_BYTES).totalMb} MB on disk by the first start:`)).toBeVisible();
  await expect(page.getByText(/curl: command not found/).first()).toBeVisible();
  const licences = page.locator(`a[href^="https://github.com/google-deepmind/mujoco_menagerie/blob/"][href$="/LICENSE"]`);
  await expect(licences).toHaveCount(MENAGERIE_MODELS.length);
  // Windows is not linked until a clean Windows run passes.
  await expect(page.locator('a[href*=".ps1"]')).toHaveCount(0);
});

test("opening the Lab copies public skills from the Library, and their videos stay there", async ({ page, request }) => {
  const onSite = (await (await request.get(`${SITE}/api/skills`)).json()) as { skill_id: string; source_robot_id: string }[];
  expect(onSite.length).toBeGreaterThan(0);
  await page.goto("/lab?robot=panda_01&task=wall_reach_v1");
  await expect(page.getByRole("region", { name: "The Library" })).toContainText(/Copied 1 new skill|Up to date/);
  expect((await (await request.get(`${ENGINE}/api/skills`)).json() as { skill_id: string; pulled_from: string }[])
    .find((s) => s.skill_id === onSite[0].skill_id)?.pulled_from).toBe(SITE);
  await page.getByRole("button", { name: /Replay its simulation/ }).click();
  await expect(page.locator("video").first()).toHaveAttribute("src", new RegExp(`^${SITE}/artifacts/`));
  await expect(page.getByText("This skill came from the Library.")).toBeVisible();
});

test("signed out, the Lab offers sign-in to share but still works", async ({ page }) => {
  await page.goto("/lab");
  await expect(page.getByRole("link", { name: "Sign in to share what you make" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Connect to my account" })).toBeHidden();
});

test("adding a catalog arm from the Library adds it to the engine, not the site", async ({ page, request }) => {
  await page.goto("/library?view=robots");
  await page.getByRole("button", { name: "+ Add a robot" }).click();
  await page.getByRole("button", { name: "Add xArm 7 to the fleet" }).click();
  const added = page.getByRole("status");
  await expect(added).toContainText("The xArm 7 is ready on your computer", { timeout: 120_000 });
  expect(await robotIds(request, ENGINE)).toContain("xarm7_01");
  expect(await robotIds(request, SITE)).not.toContain("xarm7_01");
  await added.getByRole("link", { name: "Use it in the Lab" }).click();
  await expect(page).toHaveURL(/\/lab\?robot=xarm7_01/);
  await expect(page.getByPlaceholder(/Describe a task for the xArm 7/)).toBeVisible();
});

test("uploading a robot from the Library keeps it on the engine", async ({ page, request }) => {
  await page.goto("/library?view=robots");
  await page.getByRole("button", { name: "+ Add a robot" }).click();
  await page.getByLabel("Robot model file").setInputFiles("public/examples/nimbotics-capsule-arm.xml");
  await page.getByLabel("Robot name").fill("Capsule arm");
  await page.getByRole("button", { name: "Upload and check" }).click();
  await expect(page.getByText(/The Capsule arm \(6 joints, reaches .*is on your computer/)).toBeVisible({ timeout: 60_000 });
  const uploaded = (ids: string[]) => ids.filter((id) => id.startsWith("up_"));
  expect(uploaded(await robotIds(request, ENGINE))).toHaveLength(1);
  expect(uploaded(await robotIds(request, SITE))).toHaveLength(0);
});

test("a robot learns on the engine with no site account, and the site stays empty", async ({ page, request }) => {
  const before = await skillCount(request, ENGINE);
  const siteBefore = await skillCount(request, SITE);
  await page.goto("/lab?robot=ur5e_01&task=wall_roof_v1");
  await learnOnLayout(page, "UR5e", 3);
  await expect(page.getByText("Saved on this computer")).toBeVisible({ timeout: 180_000 });
  expect(await skillCount(request, ENGINE)).toBe(before + 1);
  expect(await skillCount(request, SITE)).toBe(siteBefore);
  await expect(page.locator("video").first()).toHaveAttribute("src", new RegExp(`^${ENGINE}/artifacts/`));
});

test("a robot page's motion check runs on the engine when asked", async ({ page, request }) => {
  const siteRuns = async () => ((await (await request.get(`${SITE}/api/runs?full=false`)).json()) as unknown[]).length;
  const before = await siteRuns();
  await page.goto("/library?view=robots&open=ur5e_01");
  await page.locator("summary", { hasText: "Technical sheet" }).click();
  await page.getByRole("button", { name: "Run on my computer" }).click();
  await page.getByRole("button", { name: "Run on UR5e" }).click();
  await expect(page.getByText("Motion check passed")).toBeVisible({ timeout: 120_000 });
  const engineRuns = (await (await request.get(`${ENGINE}/api/runs?run_type=motion_check`)).json()) as { status: string }[];
  expect(engineRuns[0]?.status).toBe("succeeded");
  expect(await siteRuns()).toBe(before);
});

test("/present runs its live demo on the engine", async ({ page, request }) => {
  const before = await skillCount(request, ENGINE);
  const siteBefore = await skillCount(request, SITE);
  await page.goto("/present");
  await page.getByRole("tab", { name: "Run live" }).click();
  await expect(page.getByText("on your computer")).toBeVisible();
  await page.getByRole("button", { name: "▶ Play live demo" }).click();
  await expect(page.getByText("Executing the adaptation and recording its lineage")).toBeVisible({ timeout: 200_000 });
  await expect(page.getByRole("button", { name: "▶ Play live demo" })).toBeEnabled({ timeout: 60_000 });
  expect(await skillCount(request, ENGINE)).toBe(before + 2);
  expect(await skillCount(request, SITE)).toBe(siteBefore);
});

test("live /present without an engine says how to start one", async ({ page }) => {
  await page.route(`${ENGINE}/api/health`, (route) => route.abort());
  await page.goto("/present");
  await page.getByRole("tab", { name: "Run live" }).click();
  await expect(page.getByRole("link", { name: /start the engine/i })).toBeVisible();
  await expect(page.getByRole("button", { name: "▶ Play live demo" })).toBeDisabled();
});

test("connect, share, and the Library labels it and keeps it private until asked", async ({ page, request }) => {
  const email = `share.${Date.now()}@example.com`;
  const made = await page.request.post(`${SITE}/api/auth/register`, { data: { name: "Publisher", email, password: "correct horse battery" } });
  expect(made.status()).toBe(201);

  await page.goto("/lab?robot=ur5e_01&task=shelf_v1");
  const bar = page.getByRole("region", { name: "The Library" });
  await bar.getByRole("button", { name: "Connect to my account" }).click();
  await expect(bar).toContainText("Connected as Publisher");
  const status = await (await request.get(`${ENGINE}/api/link/status`)).text();
  expect(status).not.toContain("nimb_");

  await learnOnLayout(page, "UR5e", 3);
  await expect(page.getByText("Saved on this computer")).toBeVisible({ timeout: 180_000 });
  const before = await skillCount(request, SITE);
  await page.getByRole("button", { name: "Share to the Library" }).click();
  await expect(page.getByText(/Shared to .*your Library/)).toBeVisible({ timeout: 60_000 });

  // Private: strangers see nothing new; its owner sees it, labelled, with the usual control to make it public.
  expect(await skillCount(request, SITE)).toBe(before);
  const mine = (await (await page.request.get(`${SITE}/api/skills?mine=true`)).json()) as { skill_id: string; task: { scene_id: string }; computed_on: string }[];
  expect(mine).toHaveLength(1);
  expect(mine[0].computed_on).toBe("publisher_computer");
  await page.goto(`/library?who=mine&view=skills&open=${mine[0].task.scene_id}`);
  await expect(page.getByText(/Simulation-verified on the publisher's computer · not re-run by Nimbotics yet/).first()).toBeVisible();

  const shared = await page.request.post(`${SITE}/api/visibility`, { data: { kind: "skill", id: mine[0].skill_id, visibility: "public", confirm: true } });
  expect(shared.status(), await shared.text()).toBe(200);
  expect(await skillCount(request, SITE)).toBe(before + 1);
  const video = (await (await request.get(`${SITE}/api/runs?full=true&limit=1`)).json()) as { artifacts: { video?: string } }[];
  const served = await request.get(`${SITE}${video[0].artifacts.video}`);
  expect(served.status()).toBe(200);
  expect(served.headers()["content-type"]).toContain("video/mp4");

  // The verifier re-runs it for real, and the label changes for everyone.
  expect(runVerifier()).toContain("Verified 1, refuted 0");
  const checked = await (await request.get(`${SITE}/api/skills/${mine[0].skill_id}`)).json();
  expect(checked.capsule.verification.status).toBe("verified");
  expect(checked.capsule.verification.measured.collisions).toBe(0);
  await page.goto(`/library?view=skills&open=${mine[0].task.scene_id}`);
  await expect(page.getByText(/Simulation-verified by Nimbotics · re-run/).first()).toBeVisible();
  // With nothing left waiting, a second pass does nothing.
  expect(runVerifier()).toContain("Verified 0, refuted 0");

  // Disconnecting from the account page stops that computer sharing.
  await page.goto("/engine");
  const computers = page.getByRole("list", { name: "Connected computers" });
  await computers.getByRole("button", { name: "Disconnect" }).click();
  await expect(page.getByText("No computers are connected to your account.")).toBeVisible();
  const refused = await request.post(`${ENGINE}/api/link/share`, { data: { skill_id: await learnedAgain(request) } });
  expect(refused.status()).toBe(409);
  expect((await refused.json()).detail).toContain("connect it again");
});

test("a shared skill whose numbers are made up is caught and leaves the public Library", async ({ page, request }) => {
  await page.request.post(`${SITE}/api/auth/register`, { data: { name: "Forger", email: `forger.${Date.now()}@example.com`, password: "correct horse battery" } });
  const token = (await (await page.request.post(`${SITE}/api/tokens`, { data: { name: "forged" } })).json()).token as string;

  // A real local skill and its real run, with one claim changed: the execution time is cut in half.
  const unsent = await learnedAgain(request);
  const { capsule } = await (await request.get(`${ENGINE}/api/skills/${unsent}`)).json();
  const run = await (await request.get(`${ENGINE}/api/runs/${capsule.provenance.run_id}`)).json();
  const forged = { ...capsule, validation: { ...capsule.validation, simulated_seconds: capsule.validation.simulated_seconds / 2 } };
  const bundle = zipStored({ "manifest.json": JSON.stringify({ run, capsule: forged }), ...await fileEntries(request, run) });
  const sent = await request.post(`${SITE}/api/imports`, {
    data: bundle, headers: { authorization: `Bearer ${token}`, "content-type": "application/zip" },
  });
  expect(sent.status(), await sent.text()).toBe(201);
  const shared = await page.request.post(`${SITE}/api/visibility`, { data: { kind: "skill", id: capsule.skill_id, visibility: "public", confirm: true } });
  expect(shared.status(), await shared.text()).toBe(200);
  expect((await request.get(`${SITE}/api/skills/${capsule.skill_id}`)).status()).toBe(200);

  expect(runVerifier()).toContain("refuted 1");
  expect((await request.get(`${SITE}/api/skills/${capsule.skill_id}`)).status()).toBe(404);
  expect((await request.get(`${SITE}/api/runs/${run.run_id}`)).status()).toBe(404);

  // Its owner is told why, and cannot put it back.
  await page.goto(`/library?who=mine&view=skills&open=${capsule.task.scene_id}`);
  await expect(page.getByText(/did not hold up when the Library re-ran it.*execution time/).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Make this skill public" })).toBeHidden();
  const again = await page.request.post(`${SITE}/api/visibility`, { data: { kind: "skill", id: capsule.skill_id, visibility: "public", confirm: true } });
  expect(again.status()).toBe(409);
  expect((await again.json()).detail).toContain("did not hold up");
});
