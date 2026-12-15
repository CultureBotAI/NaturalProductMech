// Check the alkaloid tree Pages pilot in Chromium (2026-12-15).
// Input: a served alkaloids/index.html URL. Output: verified widths and record links.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");

async function verify(browser, categoryURL, width) {
  const page = await browser.newPage({ viewport: { width, height: 900 } });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  try {
    await page.goto(categoryURL);
    await page.getByRole("link", { name: "Explore alkaloids by superclass" }).click();
    const categoryLink = page.locator(".mt-chart-link").first();
    await categoryLink.focus();
    await page.keyboard.press("Enter");
    const recordLink = page.locator(".mt-record").first();
    await recordLink.waitFor();
    const categoryRoute = page.url();
    await recordLink.focus();
    await page.keyboard.press("Enter");
    const fullRecord = page.getByRole("link", { name: "Open full record" });
    await fullRecord.waitFor();
    const route = page.url();
    const id = new URL(route).hash.slice(1);
    const selected = new URLSearchParams(id).get("record");
    const records = JSON.parse(await page.locator("#mech-tree-data").textContent()).records;
    const row = records.find(record => record.id === selected);
    assert.ok(row);
    assert.equal(await page.locator(".mt-heading").textContent(), row.label);
    const filename = new URL(row.url).pathname.split("/").pop();
    const target = new URL(filename, categoryURL).href;
    assert.equal(await fullRecord.getAttribute("href"), target);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await fullRecord.click();
    assert.equal(page.url(), target);
    assert.equal(await page.locator("h1").textContent(), row.label);
    await page.goBack();
    await fullRecord.waitFor();
    assert.equal(page.url(), route);
    await page.goBack();
    await recordLink.waitFor();
    assert.equal(page.url(), categoryRoute);
    await page.goto(route);
    await fullRecord.waitFor();
    assert.equal(await page.locator(".mt-primary-id").textContent(), selected);
    assert.deepEqual(errors, []);
    console.log(`${width}px: ${selected} → ${target}, history and deep link verified`);
  } finally {
    await page.close();
  }
}

async function main() {
  const categoryURL = new URL(process.argv[2]).href;
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [1280, 320]) await verify(browser, categoryURL, width);
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
