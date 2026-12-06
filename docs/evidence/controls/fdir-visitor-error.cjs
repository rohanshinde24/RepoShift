// Post-run evidence control. Run inside the pinned, network-disabled fdir image.
// This diagnostic does not modify the acceptance profile or the generated tree.
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const assert = require("node:assert/strict");
const ts = require(
  process.env.CONTROL_TYPESCRIPT || process.cwd() + "/node_modules/typescript",
);
const checkout = process.argv[2];
const reference = process.argv[3];
if (!checkout || !reference)
  throw new Error("Provide model and reference source roots");
async function control(label, base, file, kind) {
  const sentinel = new Error("visitor-sentinel");
  let callbacks = 0;
  const dequeues = [];
  const unhandled = [];
  const handler = (reason) =>
    unhandled.push(reason === sentinel ? "visitor-sentinel" : String(reason));
  process.on("unhandledRejection", handler);
  const fakefs = {
    promises: {
      readdir: () => Promise.resolve([]),
      realpath: () => Promise.resolve("/resolved"),
      stat: () => Promise.resolve({ isDirectory: () => false }),
    },
  };
  const module = { exports: {} };
  const text = fs.readFileSync(base + "/" + file, "utf8");
  const code = ts.transpileModule(text, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2020,
      esModuleInterop: true,
    },
  }).outputText;
  vm.runInNewContext(code, {
    module,
    exports: module.exports,
    require: (name) => {
      if (name === "fs") return fakefs;
      if (name === "path") return path;
      throw new Error("Unexpected runtime import: " + name);
    },
  });
  const state = {
    queue: {
      enqueue() {},
      dequeue(error) {
        dequeues.push(error === sentinel ? "visitor-sentinel" : error);
      },
    },
    options: { suppressErrors: false },
    visited: [],
    counts: { directories: 0 },
  };
  const callback = () => {
    callbacks++;
    if (callbacks === 1) throw sentinel;
  };
  if (kind === "walk")
    module.exports.build(false)(state, ".", ".", 1, callback);
  else
    module.exports.build({ resolveSymlinks: true }, false)(
      ".",
      state,
      callback,
    );
  await new Promise((resolve) => setTimeout(resolve, 50));
  process.removeListener("unhandledRejection", handler);
  return {
    label,
    kind,
    callbacks,
    dequeues,
    unhandled,
    visitorTreatedAsFilesystemError: dequeues.includes("visitor-sentinel"),
    visitorInvokedTwice: callbacks > 1,
  };
}
(async () => {
  const rows = [];
  for (const [label, base] of [
    ["model", checkout],
    ["reference", reference],
  ]) {
    rows.push(
      await control(label, base, "src/api/functions/walk-directory.ts", "walk"),
    );
    rows.push(
      await control(
        label,
        base,
        "src/api/functions/resolve-symlink.ts",
        "resolve",
      ),
    );
  }
  assert.equal(rows[0].visitorInvokedTwice, true);
  assert.equal(rows[0].visitorTreatedAsFilesystemError, true);
  assert.equal(rows[1].visitorTreatedAsFilesystemError, true);
  for (const row of rows.slice(2)) {
    assert.equal(row.callbacks, 1);
    assert.deepEqual(row.dequeues, []);
    assert.deepEqual(row.unhandled, ["visitor-sentinel"]);
  }
  console.log(
    JSON.stringify(
      {
        kind: "post-run-diagnostic-not-an-acceptance-change",
        runtime: process.version,
        transpiler: ts.version,
        rows,
      },
      null,
      2,
    ),
  );
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
