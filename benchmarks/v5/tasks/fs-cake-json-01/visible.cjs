const assert = require("node:assert/strict");
const fs = require("node:fs");
const { readJsonFile } = require(process.env.OUTPUT + "/src/file.js");
const { title } = require(process.env.OUTPUT + "/src/summary.js");

(async () => {
  const good = "/tmp/cake-visible-good.json";
  const bad = "/tmp/cake-visible-bad.json";
  fs.writeFileSync(good, '{"title":"Migration"}');
  fs.writeFileSync(bad, "{");
  assert.deepEqual(await readJsonFile(good), { title: "Migration" });
  assert.equal(await title(good), "Migration");
  await assert.rejects(readJsonFile(bad), error => error === "Failed to parse JSON content");
})().catch(error => { console.error(error); process.exitCode = 1; });
