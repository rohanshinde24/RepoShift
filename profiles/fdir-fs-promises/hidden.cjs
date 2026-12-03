// Independent real-filesystem checks; mounted only during final verification.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { fdir } = require(path.join(process.argv[2], "dist/index.js"));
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
