const assert = require("node:assert/strict");
const fs = require("node:fs");
const { readJsonFile } = require(process.env.OUTPUT + "/src/file.js");

(async () => {
  for (const [name, value] of [["false", "false"], ["zero", "0"], ["null", "null"]]) {
    const path = `/tmp/cake-hidden-${name}.json`;
    fs.writeFileSync(path, value);
    await assert.rejects(readJsonFile(path), error => error === "Unknown Error");
  }
  await assert.rejects(readJsonFile("/tmp/cake-hidden-missing.json"), { code: "ENOENT" });
})().catch(error => { console.error(error); process.exitCode = 1; });
