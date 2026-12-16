// Verify the Natural product tree and its native record links (2026-12-15).
// Input: served Pages directory URL. Output: checked category, record and navigation status.
const assert = require("node:assert/strict");
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");

async function main() {
  const base = new URL(process.argv[2]);
  const browser = await chromium.launch({channel: "chrome"});
  const page = await browser.newPage({viewport: {width: 320, height: 900}});
  const errors = [], requests = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", request => requests.push(request.url()));
  try {
    await page.goto(new URL("index.html", base).href);
    await page.getByRole("link", {name: "Explore the natural product tree"}).click();
    const treeURL = new URL("product-tree.html", base);
    assert.equal(page.url(), treeURL.href);
    const category = page.locator(".mt-chart-link").first();
    await category.waitFor();
    const {records} = JSON.parse(await page.locator("#product-tree-data").textContent());
    const groups = new Map();
    for (const row of records) groups.set(row.group, (groups.get(row.group) || 0) + 1);
    assert.deepEqual((await page.locator(".mt-group .mt-count").allTextContents()).map(x => Number(x.replaceAll(",", ""))).sort((a,b) => a-b),
      [...groups.values()].sort((a,b) => a-b));

    await category.focus();
    await page.keyboard.press("Enter");
    const first = page.locator(".mt-record").first();
    await first.waitFor();
    const categoryURL = page.url();
    const id = await first.locator(".mt-id").textContent();
    await first.click();
    const full = page.getByRole("link", {name: "Open full record"});
    await full.waitFor();
    const destination = await full.getAttribute("href");
    assert.equal(new URL(destination).origin, base.origin);
    const deepLink = page.url();
    await full.click();
    await page.waitForURL(destination);
    assert.ok((await page.request.get(destination)).ok());
    await page.goBack();
    await full.waitFor();
    assert.equal(await page.locator(".mt-primary-id").textContent(), id);
    await page.goBack();
    await first.waitFor();
    assert.equal(page.url(), categoryURL);
    await page.goto("about:blank");
    await page.goto(deepLink);
    await full.waitFor();
    assert.equal(await page.locator(".mt-primary-id").textContent(), id);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert.deepEqual(errors, []);
    console.log("Verified Natural product tree, " + id + ", native record, history and direct link.");
  } finally { await browser.close(); }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
