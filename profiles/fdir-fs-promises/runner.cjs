// Commands and completion receipts are trusted profile code.
const fs = require("node:fs");
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");
const { spawnSync, fork } = require("node:child_process");
const phase = process.argv[2];
if (!["build", "visible", "hidden"].includes(phase))
  throw new Error("Unsupported profile phase");
const work = "/tmp/repository";
fs.mkdirSync(work, { recursive: true });
fs.cpSync("/input", work, {
  recursive: true,
  filter: (path) => !path.split("/").includes(".git"),
});
if (phase === "visible") {
  fs.cpSync("/workspace/repository/node_modules", `${work}/node_modules`, {
    recursive: true,
    verbatimSymlinks: true,
  });
} else {
  fs.symlinkSync(
    "/workspace/repository/node_modules",
    `${work}/node_modules`,
    "dir",
  );
}
fs.mkdirSync("/tmp/vitest-cache", { recursive: true });
fs.mkdirSync("/tmp/vite-cache", { recursive: true });
const env = { ...process.env, CI: "true", npm_config_cache: "/tmp/npm-cache" };
function run(command, args, allowFailure = false) {
  const result = spawnSync(command, args, {
    cwd: work,
    env,
    stdio: "inherit",
    timeout: 100000,
  });
  if (result.error) throw result.error;
  if (result.status !== 0 && !allowFailure) process.exit(result.status ?? 1);
  return result.status ?? 1;
}
if (phase !== "visible") run("npm", ["run", "build"]);
if (phase === "visible") {
  const status = run(
    "npm",
    [
      "test",
      "--",
      "--threads=false",
      "--reporter=json",
      "--outputFile=/tmp/upstream-tests.json",
    ],
    true,
  );
  const report = JSON.parse(
    fs.readFileSync("/tmp/upstream-tests.json", "utf8"),
  );
  if (status !== 0 || !report.success) {
    const failures = (report.testResults ?? [])
      .flatMap((suite) =>
        (suite.assertionResults ?? [])
          .filter((test) => test.status === "failed")
          .map((test) => ({
            test: String(test.fullName ?? test.title).slice(0, 200),
            messages: (test.failureMessages ?? [])
              .slice(0, 1)
              .map((message) => String(message).slice(0, 800)),
          })),
      )
      .slice(0, 3);
    console.error(
      JSON.stringify(
        {
          kind: "upstream-test-failures",
          passed: report.numPassedTests,
          failed: report.numFailedTests,
          failures,
        },
        null,
        2,
      ),
    );
    process.exit(status || 1);
  }
  assert.equal(report.success, true);
  assert.equal(report.numTotalTests, 103);
  assert.equal(report.numPassedTests, 103);
  assert.equal(report.numFailedTests, 0);
  assert.equal(report.numPendingTests, 0);
  console.log(
    "Upstream test receipt verified: 103 passed, 0 failed, 0 skipped",
  );
}
if (phase === "hidden") {
  const nonce = randomUUID();
  let completed = false;
  const child = fork("/checks/check.cjs", [work], {
    cwd: work,
    env: { ...env, REPOSHIFT_CHECK_NONCE: nonce },
    stdio: ["ignore", "inherit", "inherit", "ipc"],
  });
  const timeout = setTimeout(() => child.kill("SIGKILL"), 100000);
  child.on("message", (message) => {
    if (message?.kind === "reposhift-check-complete" && message.nonce === nonce)
      completed = true;
  });
  child.on("error", (error) => {
    console.error(error);
    process.exitCode = 1;
  });
  child.on("exit", (code) => {
    clearTimeout(timeout);
    if (code !== 0 || !completed) process.exitCode = 1;
  });
}
