import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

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
  await expect(page.getByText("make engine")).toBeVisible();
  await page.unroute(`${ENGINE}/api/health`);
  await expect(page.getByText("on your computer")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Start the Nimbotics engine" })).toBeHidden();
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
  await page.goto("/lab?robot=ur5e_01&task=wall_reach_v1");
  await page.getByRole("button", { name: "Let the UR5e learn it" }).click();
  await expect(page.getByText("Saved on this computer")).toBeVisible({ timeout: 180_000 });
  expect(await skillCount(request, ENGINE)).toBe(before + 1);
  expect(await skillCount(request, SITE)).toBe(0);
  await expect(page.locator("video").first()).toHaveAttribute("src", new RegExp(`^${ENGINE}/artifacts/`));
});

test("a robot page's motion check runs on the engine when asked", async ({ page, request }) => {
  await page.goto("/library?view=robots&open=ur5e_01");
  await page.locator("summary", { hasText: "Technical sheet" }).click();
  await page.getByRole("button", { name: "Run on my computer" }).click();
  await page.getByRole("button", { name: "Run on UR5e" }).click();
  await expect(page.getByText("Motion check passed")).toBeVisible({ timeout: 120_000 });
  const engineRuns = (await (await request.get(`${ENGINE}/api/runs?run_type=motion_check`)).json()) as { status: string }[];
  expect(engineRuns[0]?.status).toBe("succeeded");
  expect(await (await request.get(`${SITE}/api/runs`)).json()).toEqual([]);
});

test("/present runs its live demo on the engine", async ({ page, request }) => {
  const before = await skillCount(request, ENGINE);
  await page.goto("/present");
  await page.getByRole("tab", { name: "Run live" }).click();
  await expect(page.getByText("on your computer")).toBeVisible();
  await page.getByRole("button", { name: "▶ Play live demo" }).click();
  await expect(page.getByText("Executing the adaptation and recording its lineage")).toBeVisible({ timeout: 200_000 });
  await expect(page.getByRole("button", { name: "▶ Play live demo" })).toBeEnabled({ timeout: 60_000 });
  expect(await skillCount(request, ENGINE)).toBe(before + 2);
  expect(await skillCount(request, SITE)).toBe(0);
});

test("live /present without an engine says how to start one", async ({ page }) => {
  await page.route(`${ENGINE}/api/health`, (route) => route.abort());
  await page.goto("/present");
  await page.getByRole("tab", { name: "Run live" }).click();
  await expect(page.getByRole("link", { name: /start the engine/i })).toBeVisible();
  await expect(page.getByRole("button", { name: "▶ Play live demo" })).toBeDisabled();
});
