// Verify the Natural product tree and its native record links (2026-12-15).
// Input: served Pages directory URL. Output: checked category, record and navigation status.
const checkTreeSkip = require("./tree_skip_check.cjs");
const assert = require("node:assert/strict");
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright");

async function main() {
  const base = new URL(process.argv[2]);
  if (!base.pathname.endsWith("/")) base.pathname += "/";
  const browser = await chromium.launch({channel: process.env.PLAYWRIGHT_CHANNEL});
  const page = await browser.newPage({viewport: {width: 320, height: 900}, locale: "en-US"});
  const errors = [];
  const fits = () => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", request => { if (!request.url().startsWith(base.href)) errors.push(request.url()); });
  page.on("requestfailed", request => { if (request.failure()?.errorText !== "net::ERR_ABORTED") errors.push(request.url()); });
  page.on("response", response => { if (response.status() >= 400) errors.push(response.url()); });
  try {
    await checkTreeSkip(browser, new URL("product-tree.html#group=Amino+acids+and+peptides&category=Oligopeptides&page=2", base));
    await page.goto(new URL("index.html", base).href);
    await page.getByRole("link", {name: "Explore the natural product tree"}).click();
    const treeURL = new URL("product-tree.html", base);
    await page.waitForURL(treeURL.href);
    const category = page.locator(".mt-chart-link").first();
    await category.waitFor();
    const {records} = JSON.parse(await page.locator("#product-tree-data").textContent());
    const groups = new Map();
    for (const row of records) groups.set(row.group, (groups.get(row.group) || 0) + 1);
    const shown = await page.locator(".mt-group").evaluateAll(nodes => nodes.map(node => [
      node.querySelector(".mt-group-label").textContent,
      Number(node.querySelector(".mt-count").textContent.replaceAll(",", "")),
    ]));
    assert.deepEqual(new Map(shown), groups);
    assert.ok(await fits());

    await category.focus();
    await page.keyboard.press("Enter");
    const first = page.locator(".mt-record").first();
    await first.waitFor();
    assert.ok(await fits());
    const categoryURL = page.url();
    const id = await first.locator(".mt-id").textContent();
    await first.click();
    const full = page.getByRole("link", {name: "Open full record"});
    await full.waitFor();
    const destination = await full.getAttribute("href");
    const source = records.find(record => record.id === id);
    assert.equal(destination, new URL(source.url, base).href);
    const deepLink = page.url();
    await full.click();
    await page.waitForURL(destination);
    await page.getByRole("heading", {level: 1, name: source.label, exact: true}).waitFor();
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
    assert.ok(await fits());
    if (process.argv[3]) {
      const downloaded = await browser.newPage();
      try {
        await downloaded.goto(new URL("file://" + require("node:path").resolve(process.argv[3])).href + new URL(deepLink).hash);
        await downloaded.locator("#file-note:visible").waitFor();
        const published = await downloaded.getByRole("link", {name: "Open full record"}).getAttribute("href");
        assert.equal(published, new URL(source.url, "https://culturebotai.github.io/NaturalProductMech/pages/").href);
      } finally { await downloaded.close(); }
    }
    assert.deepEqual(errors, []);
    console.log("Verified Natural product tree, " + id + ", native record, history and direct link.");
  } finally { await browser.close(); }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
