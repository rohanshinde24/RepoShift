const fs = require("node:fs");
const { readTextFile } = require(process.env.OUTPUT + "/src/file.js");

async function observe(action) {
  try { return { ok: true, value: await action() }; }
  catch (error) { return { ok: false, name: error.name, message: error.message }; }
}

(async () => {
  const path = "/tmp/blender-probe.txt";
  fs.writeFileSync(path, " hello \n");
  const cases = [
    { id: "content", result: await observe(() => readTextFile(path)) },
    { id: "missing", result: await observe(() => readTextFile("/tmp/blender-probe-missing.txt")) },
  ];
  process.stdout.write(JSON.stringify({ cases }));
})().catch(error => { console.error(error); process.exitCode = 1; });
