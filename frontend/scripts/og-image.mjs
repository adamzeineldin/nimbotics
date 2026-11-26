// Capture the link-preview card (app/opengraph-image.png) from the real home page hero, at the 1200x630 size X and others expect.
// Usage, with the frontend running: node scripts/og-image.mjs
// Motion is switched off for the capture, so the hero's grid holds its first robot (the arm) and every run gives the same card.
import { chromium } from "@playwright/test";

// localhost, not 127.0.0.1: the dev server blocks its scripts on other origins.
const WEB = process.env.WEB ?? "http://localhost:3000";
const OUT = new URL("../app/opengraph-image.png", import.meta.url).pathname;
const SIZE = { width: 1200, height: 630 };
const SETTLE_MS = 1500;

// Keep only the logo, the headline and the robot. X draws the domain over the card's bottom-left corner, so the copy sits above it.
const CARD_CSS = `
  nextjs-portal, header.site-header ~ *:not(main), header.site-header nav, header.site-header a[aria-label] ~ *,
  [data-home-hero] p, [data-home-hero] > div, [data-home-hero] ~ *, .morph-label { display: none !important; }
  header.site-header { position: fixed; inset: 36px auto auto 28px; z-index: 50; background: none; backdrop-filter: none; }
  [data-home-hero] { position: fixed; inset: 0; max-width: none; margin: 0; padding: 40px 40px 0 64px; display: grid;
    grid-template-columns: 1fr 500px; align-items: center; gap: 24px; text-align: left; background: var(--bg); }
  [data-home-hero] h1 { grid-area: 1 / 1; font-size: 62px; line-height: 1.06; }
  [data-home-hero] h1 span { display: block; }
  [data-home-hero] svg { grid-area: 1 / 2; width: 500px; }
`;

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: SIZE, deviceScaleFactor: 1, reducedMotion: "reduce" });
  await page.goto(WEB, { waitUntil: "load" });
  await page.locator("[data-home-hero] svg").waitFor();
  await page.addStyleTag({ content: CARD_CSS });
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(SETTLE_MS);
  await page.screenshot({ path: OUT });
  console.log("saved", OUT);
} finally {
  await browser.close();
}
