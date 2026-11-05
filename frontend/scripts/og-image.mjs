// Capture the link-preview card (app/opengraph-image.png) from the real landing hero, at the 1200x630 size X and others expect.
// Usage, with the frontend running: node scripts/og-image.mjs
// The particle arm is random, so each run differs slightly; the page's own art and copy are what get captured.
import { chromium } from "@playwright/test";

// localhost, not 127.0.0.1: the dev server blocks its scripts on other origins, and the arm would never draw.
const WEB = process.env.WEB ?? "http://localhost:3000";
const OUT = new URL("../app/opengraph-image.png", import.meta.url).pathname;
const SIZE = { width: 1200, height: 630 };
const SETTLE_MS = 1500;

// Keep only the logo and the hero. X draws the domain over the card's bottom-left corner, so the copy sits above it.
const CARD_CSS = `
  nextjs-portal, header.site-header ~ *:not(main), header.site-header nav, header.site-header a[aria-label] ~ *,
  .hero-copy p, .hero-copy .button-primary, .hero-copy .button-secondary, [data-landing-hero] ~ * { display: none !important; }
  header.site-header { position: fixed; inset: 40px auto auto 24px; background: none; backdrop-filter: none; }
  .landing-hero { position: fixed; inset: 0; margin: 0; padding: 0 56px 40px; min-height: 0; height: ${SIZE.height}px; border: 0; }
  .hero-copy { max-width: 400px; } /* The arm dims near this box, so it stays narrower than the headline to keep the gripper bright. */
  .hero-copy h1 { margin-top: 0; width: 500px; font-size: 64px; }
`;

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: SIZE, deviceScaleFactor: 1, reducedMotion: "reduce" });
  await page.goto(WEB, { waitUntil: "load" });
  await page.locator("[data-landing-hero] canvas").waitFor();
  await page.addStyleTag({ content: CARD_CSS });
  await page.evaluate(() => { document.documentElement.dataset.theme = "dark"; });
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(SETTLE_MS);
  await page.screenshot({ path: OUT });
  console.log("saved", OUT);
} finally {
  await browser.close();
}
