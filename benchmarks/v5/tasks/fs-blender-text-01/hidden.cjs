const assert = require("node:assert/strict");
const fs = require("node:fs");
const { readTextFile } = require(process.env.OUTPUT + "/src/file.js");

(async () => {
  const path = "/tmp/blender-hidden.txt";
  fs.writeFileSync(path, "é\n雪\n");
  assert.equal(await readTextFile(path), "é\n雪\n");
  await assert.rejects(readTextFile("/tmp/blender-hidden-missing.txt"), {
    name: "Error",
    message: "Could not read the file: /tmp/blender-hidden-missing.txt",
  });
})().catch(error => { console.error(error); process.exitCode = 1; });
