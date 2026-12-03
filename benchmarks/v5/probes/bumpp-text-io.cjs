const fs = require("node:fs");
const { readTextFile, writeTextFile } = require(process.env.OUTPUT + "/src/file.js");

async function observe(action) {
  try { return { ok: true, value: await action() }; }
  catch (error) { return { ok: false, name: error.name, code: error.code ?? null }; }
}

(async () => {
  const path = "/tmp/bumpp-probe.txt";
  fs.writeFileSync(path, "hello");
  const cases = [
    { id: "read", result: await observe(() => readTextFile("bumpp-probe.txt", "/tmp")) },
    { id: "missing", result: await observe(() => readTextFile("bumpp-probe-missing.txt", "/tmp")) },
    { id: "write", result: await observe(() => writeTextFile({ path, data: "goodbye" })) },
    { id: "written", result: await observe(() => readTextFile("bumpp-probe.txt", "/tmp")) },
  ];
  process.stdout.write(JSON.stringify({ cases }));
})().catch(error => { console.error(error); process.exitCode = 1; });
