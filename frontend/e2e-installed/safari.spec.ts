import { expect, test, type Page } from "@playwright/test";
import { reasonMessage } from "../lib/engineReach";

// The site over https, as it is hosted, and an installed engine at its default address (playwright.installed.config.ts
// with NIMBOTICS_E2E_HTTPS=1). Safari's engine refuses http addresses from an https page, so the Lab must say so
// instead of telling the visitor to start an engine that is already running.
const ENGINE = "http://localhost:17860"; // the site's default engine address (lib/api.ts)
const SAFARI = reasonMessage("blocked", ENGINE);

/** What the page's own fetch of the engine's health gives: the engine's mode, or the browser's error. */
async function engineFromPage(page: Page): Promise<string> {
  return page.evaluate(async (base) => {
    try {
      const health = (await (await fetch(`${base}/api/health`)).json()) as { mode?: string };
      return `answered: ${health.mode}`;
    } catch (error) {
      return `failed: ${String(error)}`;
    }
  }, ENGINE);
}

test.describe("Safari on the https site", () => {
  test.skip(({ browserName }) => browserName !== "webkit", "Safari's engine only");

  test("WebKit itself cannot reach the running engine from this page", async ({ page, request }) => {
    expect((await (await request.get(`${ENGINE}/api/health`)).json()).mode).toBe("engine");
    await page.goto("/engine");
    const seen = await engineFromPage(page);
    test.info().annotations.push({ type: "webkit fetch", description: seen });
    expect(seen).toMatch(/^failed: /);
  });

  test("the Lab names Safari instead of showing the start steps", async ({ page }) => {
    await page.goto("/lab");
    await expect(page.getByRole("heading", { name: SAFARI.title })).toBeVisible();
    await expect(page.getByText(SAFARI.text)).toBeVisible();
    await expect(page.getByRole("heading", { name: "Start the Nimbotics engine" })).toHaveCount(0);
    await expect(page.getByLabel("Install command")).toHaveCount(0);
    await expect(page.getByLabel("Start command")).toHaveCount(0);
    await expect(page.getByText(/Looking for the engine/)).toHaveCount(0);
  });

  test("/engine says so above the install steps", async ({ page }) => {
    await page.goto("/engine");
    await expect(page.getByRole("note").filter({ hasText: SAFARI.text })).toContainText("You can still install it from here.");
  });
});

test.describe("Chromium on the same https site", () => {
  test.skip(({ browserName }) => browserName !== "chromium", "the control for Safari's case");

  test("reaches the installed engine, and the Lab uses it", async ({ page }) => {
    await page.goto("/engine");
    expect(await engineFromPage(page)).toBe("answered: engine");
    await expect(page.getByRole("note").filter({ hasText: SAFARI.text })).toHaveCount(0);
    await page.goto("/lab");
    await expect(page.getByText("on your computer")).toBeVisible();
    await expect(page.getByRole("heading", { name: SAFARI.title })).toHaveCount(0);
  });
});
