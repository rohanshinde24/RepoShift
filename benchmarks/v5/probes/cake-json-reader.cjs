const fs = require("node:fs");
const { readJsonFile } = require(process.env.OUTPUT + "/src/file.js");

async function observe(action) {
  try { return { ok: true, value: await action() }; }
  catch (error) { return { ok: false, name: error?.name ?? null, code: error?.code ?? null, value: String(error) }; }
}

(async () => {
  const valid = "/tmp/cake-probe-valid.json";
  const invalid = "/tmp/cake-probe-invalid.json";
  const falsey = "/tmp/cake-probe-false.json";
  fs.writeFileSync(valid, '{"title":"RepoShift"}');
  fs.writeFileSync(invalid, "{");
  fs.writeFileSync(falsey, "false");
  const cases = [
    { id: "valid", result: await observe(() => readJsonFile(valid)) },
    { id: "invalid", result: await observe(() => readJsonFile(invalid)) },
    { id: "falsey", result: await observe(() => readJsonFile(falsey)) },
    { id: "missing", result: await observe(() => readJsonFile("/tmp/cake-probe-missing.json")) },
  ];
  process.stdout.write(JSON.stringify({ cases }));
})().catch(error => { console.error(error); process.exitCode = 1; });
