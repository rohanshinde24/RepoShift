const assert = require("node:assert/strict");
const fs = require("node:fs");
const { preview } = require(process.env.OUTPUT + "/src/preview.js");
const { readTextFile } = require(process.env.OUTPUT + "/src/file.js");

(async () => {
  const path = "/tmp/blender-visible.txt";
  fs.writeFileSync(path, "  Blender\n");
  assert.equal(await readTextFile(path), "  Blender\n");
  assert.equal(await preview(path), "Blender");
  await assert.rejects(readTextFile("/tmp/blender-missing.txt"), {
    name: "Error",
    message: "Could not read the file: /tmp/blender-missing.txt",
  });
})().catch(error => { console.error(error); process.exitCode = 1; });
