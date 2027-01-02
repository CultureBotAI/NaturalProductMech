const assert = require("node:assert/strict");

async function checkSkip(page, route, jsEnabled) {
  await page.goto(route.href);
  const records = page.locator(".mt-record .mt-id");
  let ids;
  if (jsEnabled) {
    await records.first().waitFor();
    ids = await records.allTextContents();
    assert.match(await page.locator(".mt-heading").textContent(), /Page 2 of/);
  }
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", {name: "Skip to main content", exact: true});
  assert.ok(await skip.evaluate(link => link === document.activeElement));
  const nativeURL = await skip.evaluate(link => link.href);
  await page.keyboard.press("Enter");
  assert.equal(page.url(), jsEnabled ? route.href : nativeURL);
  assert.ok(await page.locator("main").evaluate(main => main === document.activeElement));
  if (jsEnabled) assert.deepEqual(await records.allTextContents(), ids);
}

module.exports = async function checkTreeSkip(browser, route) {
  for (const width of [320, 390, 1280]) {
    for (const javaScriptEnabled of [true, false]) {
      const page = await browser.newPage({viewport: {width, height: 850}, javaScriptEnabled});
      try { await checkSkip(page, route, javaScriptEnabled); }
      finally { await page.close(); }
    }
  }
};
