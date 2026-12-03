const assert = require("node:assert/strict");
const fs = require("node:fs");
const { readTextFile, writeTextFile } = require(process.env.OUTPUT + "/src/file.js");
const { appendLine } = require(process.env.OUTPUT + "/src/notes.js");

(async () => {
  const dir = "/tmp";
  const name = "bumpp-visible.txt";
  fs.writeFileSync(`${dir}/${name}`, "one\n");
  assert.deepEqual(await readTextFile(name, dir), { path: `${dir}/${name}`, data: "one\n" });
  assert.equal(await appendLine(name, dir, "two"), "one\ntwo\n");
  assert.equal(fs.readFileSync(`${dir}/${name}`, "utf8"), "one\ntwo\n");
  await writeTextFile({ path: `${dir}/${name}`, data: "replaced" });
  assert.equal(fs.readFileSync(`${dir}/${name}`, "utf8"), "replaced");
})().catch(error => { console.error(error); process.exitCode = 1; });
