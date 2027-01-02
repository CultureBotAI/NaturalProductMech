// Check the alkaloid tree Pages pilot in Chromium (2026-12-15).
// Input: a served alkaloids/index.html URL. Output: verified widths and record links.
const checkTreeSkip = require("./tree_skip_check.cjs");
const assert = require("node:assert/strict");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");

async function checkWidth(page, view) {
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), view);
}

async function verify(browser, categoryURL, width) {
  const page = await browser.newPage({ viewport: { width, height: 900 } });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  try {
    await page.goto(categoryURL);
    await page.getByRole("link", { name: "Explore alkaloids by superclass" }).click();
    const categoryLink = page.locator(".mt-chart-link").first();
    await categoryLink.waitFor();
    await checkWidth(page, "classification overview");
    const snapshot = JSON.parse(await page.locator("#mech-tree-data").textContent());
    const unassigned = snapshot.records.filter(record => record.group === snapshot.unassigned_group);
    assert.equal(await page.locator(".mt-category:visible").count(), snapshot.superclass_count);
    assert.equal(await page.locator(".mt-category").filter({ hasText: snapshot.unassigned_group }).count(), 0);
    if (unassigned.length) {
      await page.locator("#unassigned summary").focus();
      await page.keyboard.press("Enter");
      const links = page.locator("#unassigned a:visible");
      assert.equal(await links.count(), unassigned.length);
      await checkWidth(page, "expanded list of records without assignments");
      await page.keyboard.press("Enter");
    }
    await categoryLink.focus();
    await page.keyboard.press("Enter");
    const recordLink = page.locator(".mt-record").first();
    await recordLink.waitFor();
    await checkWidth(page, "superclass records");
    const categoryRoute = page.url();
    await recordLink.focus();
    await page.keyboard.press("Enter");
    const fullRecord = page.getByRole("link", { name: "Open full record" });
    await fullRecord.waitFor();
    const route = page.url();
    const selected = new URLSearchParams(new URL(route).hash.slice(1)).get("record");
    const row = snapshot.records.find(record => record.id === selected);
    assert.ok(row);
    assert.equal(await page.locator(".mt-heading").textContent(), row.label);
    const scope = page.locator(".mt-pane").getByText("This tree shows superclass assignments.", { exact: false });
    assert.equal(await scope.count(), 1);
    const filename = new URL(row.url).pathname.split("/").pop();
    const target = new URL(filename, categoryURL).href;
    assert.equal(await fullRecord.getAttribute("href"), target);
    await checkWidth(page, "selected record");
    await Promise.all([page.waitForURL(target), fullRecord.click()]);
    assert.equal(await page.locator("h1").textContent(), row.label);
    await page.goBack();
    await fullRecord.waitFor();
    assert.equal(page.url(), route);
    await page.goBack();
    await recordLink.waitFor();
    assert.equal(page.url(), categoryRoute);
    const cold = await browser.newPage({ viewport: { width, height: 900 } });
    try {
      cold.on("pageerror", error => errors.push(error.message));
      await cold.goto(route);
      await cold.getByRole("link", { name: "Open full record" }).waitFor();
      assert.equal(await cold.locator(".mt-primary-id").textContent(), selected);
      assert.equal(await cold.locator(".mt-pane").getByText("This tree shows superclass assignments.",
        { exact: false }).count(), 1);
      if (unassigned.length) {
        const lookup = cold.getByRole("textbox", { name: "Open a record by ID" });
        await lookup.fill(unassigned[0].id);
        await lookup.press("Enter");
        await cold.getByRole("heading", { name: unassigned[0].label, exact: true }).waitFor();
        assert.equal(await cold.locator(".mt-primary-id").textContent(), unassigned[0].id);
      }
    } finally {
      await cold.close();
    }
    assert.deepEqual(errors, []);
    console.log(`${width}px: ${selected} → ${target}, history, cold deep link and unassigned lookup verified`);
  } finally {
    await page.close();
  }
}

async function verifyPortableLinks(browser) {
  const page = await browser.newPage();
  try {
    const file = path.resolve(__dirname, "../../pages/alkaloids/tree/index.html");
    await page.goto(pathToFileURL(file).href);
    const snapshot = JSON.parse(await page.locator("#mech-tree-data").textContent());
    const record = snapshot.records[0];
    const lookup = page.getByRole("textbox", { name: "Open a record by ID" });
    await lookup.fill(record.id);
    await lookup.press("Enter");
    const link = page.getByRole("link", { name: "Open full record" });
    await link.waitFor();
    assert.equal(await link.getAttribute("href"), record.url);
    const unassigned = snapshot.records.filter(row => row.group === snapshot.unassigned_group);
    assert.deepEqual(await page.locator("#unassigned a").evaluateAll(links => links.map(item => item.href)),
      unassigned.map(row => row.url));
    console.log("Local file: native record links resolve to the published catalogue.");
  } finally {
    await page.close();
  }
}

async function main() {
  const categoryURL = new URL(process.argv[2]).href;
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    await checkTreeSkip(browser, new URL("tree/index.html#group=Alkaloids&category=Tryptophan+alkaloids&page=2", categoryURL));
    for (const width of [1280, 320]) await verify(browser, categoryURL, width);
    await verifyPortableLinks(browser);
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
