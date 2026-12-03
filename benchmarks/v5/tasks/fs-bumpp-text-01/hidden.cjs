const assert = require("node:assert/strict");
const fs = require("node:fs");
const { readTextFile, writeTextFile } = require(process.env.OUTPUT + "/src/file.js");

(async () => {
  const path = "/tmp/bumpp-hidden.txt";
  fs.writeFileSync(path, "雪\n");
  assert.deepEqual(await readTextFile("bumpp-hidden.txt", "/tmp"), { path, data: "雪\n" });
  await assert.rejects(readTextFile("bumpp-hidden-missing.txt", "/tmp"), { code: "ENOENT" });
  await assert.rejects(writeTextFile({ path: "/tmp", data: "bad" }), { code: "EISDIR" });
})().catch(error => { console.error(error); process.exitCode = 1; });
