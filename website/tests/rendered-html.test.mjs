import assert from "node:assert/strict";
import test from "node:test";

async function render() {
  const serverUrl = new URL("../dist/server/index.js", import.meta.url);
  serverUrl.searchParams.set("test", `${process.pid}-${Date.now()}`);
  const { default: handler } = await import(serverUrl.href);
  return handler(new Request("http://localhost/", { headers: { accept: "text/html" } }), { waitUntil() {} });
}

test("server-renders the Forecast Studio dashboard", async () => {
  const response = await render();
  assert.equal(response.status, 200);
  const html = await response.text();
  assert.match(html, /<title>Forecast Studio<\/title>/i);
  assert.match(html, /From MIS to a decision-ready financial plan/i);
  assert.match(html, /Download MIS template/i);
  assert.match(html, /Business-plan context/i);
  assert.match(await (await import("node:fs/promises")).readFile(new URL("../app/page.tsx", import.meta.url), "utf8"), /Uploaded actual-data review/);
  assert.match(await (await import("node:fs/promises")).readFile(new URL("../app/page.tsx", import.meta.url), "utf8"), /Generate AI business plan/);
  assert.doesNotMatch(html, /Your site is taking shape|react-loading-skeleton|codex-preview|chatgpt/i);
});
