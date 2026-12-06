// Independent real-filesystem checks; mounted only during final verification.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { fork } = require("node:child_process");
const { randomUUID } = require("node:crypto");
const { fdir } = require(path.join(process.argv[2], "dist/index.js"));

// Run throwing visitors separately from the real-filesystem checks. This tests
// compiled helpers with controlled filesystem outcomes, including visitor throws
// in readdir's rejection handler. A downstream catch must never consume them.
async function visitorExceptionControls() {
  const walk = require(
    path.join(process.argv[2], "dist/api/functions/walk-directory.js"),
  ).build(false);
  const resolve = require(
    path.join(process.argv[2], "dist/api/functions/resolve-symlink.js"),
  ).build({ resolveSymlinks: true }, false);
  let cases = 0;
  for (const suppressErrors of [false, true]) {
    for (const scenario of [
      "walk-success",
      "walk-failure",
      "resolve-success",
    ]) {
      const visitorError = new Error("visitor sentinel");
      const filesystemError = new Error("filesystem sentinel");
      const unhandled = [];
      const capture = (error) => unhandled.push(error);
      const originals = Object.fromEntries(
        ["readdir", "realpath", "stat"].map((name) => [
          name,
          fs.promises[name],
        ]),
      );
      let callbacks = 0;
      let enqueues = 0;
      const dequeues = [];
      const state = {
        queue: {
          enqueue() {
            enqueues++;
          },
          dequeue(error) {
            dequeues.push(error);
          },
        },
        options: { suppressErrors },
        visited: [],
        counts: { directories: 0 },
      };
      process.on("unhandledRejection", capture);
      try {
        fs.promises.readdir = () =>
          scenario === "walk-failure"
            ? Promise.reject(filesystemError)
            : Promise.resolve([]);
        fs.promises.realpath = () => Promise.resolve("/resolved");
        fs.promises.stat = () => Promise.resolve({ isDirectory: () => false });
        const visitor = () => {
          callbacks++;
          throw visitorError;
        };
        if (scenario.startsWith("walk")) walk(state, ".", ".", 1, visitor);
        else resolve(".", state, visitor);
        await new Promise((resolve) => setTimeout(resolve, 30));
        assert.equal(enqueues, 1, `${scenario}: enqueue once`);
        assert.equal(
          callbacks,
          1,
          `${scenario}: visitor must run exactly once`,
        );
        assert.deepEqual(
          dequeues,
          [],
          `${scenario}: visitor error must not trigger filesystem completion`,
        );
        assert.deepEqual(
          unhandled,
          [visitorError],
          `${scenario}: preserve the original visitor rejection`,
        );
        cases++;
      } finally {
        for (const [name, original] of Object.entries(originals))
          fs.promises[name] = original;
        process.removeListener("unhandledRejection", capture);
      }
    }
  }
  process.send(
    {
      kind: "visitor-controls-complete",
      cases,
      nonce: process.env.REPOSHIFT_VISITOR_NONCE,
    },
    () => process.disconnect(),
  );
}

async function checkThrowingVisitors() {
  const nonce = randomUUID();
  await new Promise((resolve, reject) => {
    let completed = false;
    const child = fork(__filename, [process.argv[2], "visitor-controls"], {
      env: { ...process.env, REPOSHIFT_VISITOR_NONCE: nonce },
      stdio: ["ignore", "inherit", "inherit", "ipc"],
    });
    const timeout = setTimeout(() => child.kill("SIGKILL"), 5000);
    child.on("message", (message) => {
      if (
        message?.kind === "visitor-controls-complete" &&
        message.cases === 6 &&
        message.nonce === nonce
      )
        completed = true;
    });
    child.on("error", reject);
    child.on("exit", (code, signal) => {
      clearTimeout(timeout);
      if (code === 0 && !signal && completed) resolve();
      else
        reject(
          new Error(
            "Visitor-exception verification did not complete successfully",
          ),
        );
    });
  });
  console.log("Visitor-exception controls passed: 6");
}

if (process.argv[3] === "visitor-controls") {
  visitorExceptionControls().catch((error) => {
    console.error(error);
    process.exit(1);
  });
} else {
  (async () => {
    const root = fs.mkdtempSync("/tmp/reposhift-fdir-");
    fs.mkdirSync(path.join(root, "nested"));
    fs.writeFileSync(path.join(root, "a.txt"), "a");
    fs.writeFileSync(path.join(root, "nested/b.txt"), "b");
    fs.symlinkSync(path.join(root, "nested/b.txt"), path.join(root, "link"));
    fs.symlinkSync(path.join(root, "missing"), path.join(root, "broken"));
    const original = {};
    const calls = { readdir: 0, realpath: 0, stat: 0 };
    for (const method of Object.keys(calls)) {
      original[method] = fs.promises[method];
      fs.promises[method] = (...args) => {
        calls[method]++;
        return original[method](...args);
      };
    }
    const get = () => new fdir().withFullPaths().withSymlinks().crawl(root);
    const expected = get().sync().sort();
    const actual = (await get().withPromise()).sort();
    assert.deepEqual(actual, expected);
    assert.equal(actual.length, 3);
    assert.ok(
      Object.values(calls).every((count) => count > 0),
      "Native promise operations must execute",
    );
    let callbacks = 0;
    await new Promise((resolve, reject) => {
      get().withCallback((error, files) => {
        callbacks++;
        if (error) return reject(error);
        try {
          assert.deepEqual(files.sort(), expected);
          resolve();
        } catch (failure) {
          reject(failure);
        }
      });
    });
    await new Promise((resolve) => setTimeout(resolve, 50));
    assert.equal(callbacks, 1);
    fs.unlinkSync(path.join(root, "broken"));
    const sentinel = Object.assign(new Error("injected filesystem failure"), {
      code: "EACCES",
    });
    for (const method of Object.keys(calls)) {
      const prior = fs.promises[method];
      fs.promises[method] = () => Promise.reject(sentinel);
      await assert.rejects(
        () => new fdir().withErrors().withSymlinks().crawl(root).withPromise(),
        (error) => error === sentinel,
      );
      fs.promises[method] = prior;
    }
    assert.deepEqual(
      await new fdir().crawl(path.join(root, "absent")).withPromise(),
      [],
    );
    await assert.rejects(
      () =>
        new fdir().withErrors().crawl(path.join(root, "absent")).withPromise(),
      { code: "ENOENT" },
    );
    await checkThrowingVisitors();
    if (!process.send) throw new Error("Evaluator IPC is required");
    process.send(
      {
        kind: "reposhift-check-complete",
        nonce: process.env.REPOSHIFT_CHECK_NONCE,
      },
      () => process.disconnect(),
    );
    console.log("Independent native-filesystem checks passed");
  })().catch((error) => {
    console.error(error);
    process.exitCode = 1;
  });
}
