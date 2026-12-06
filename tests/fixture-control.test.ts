import test from "node:test";
import assert from "node:assert/strict";
import {
  mkdtemp,
  writeFile,
  readFile,
  readdir,
  rm,
  stat,
} from "node:fs/promises";
import { spawnSync } from "node:child_process";
import path from "node:path";
import os from "node:os";
import { ROOT } from "../src/core.js";
import {
  assertFixtureControl,
  createFixtureDirectory,
} from "../scripts/fixture-control.js";

test("fixture diagnostics survive failure without replacing the last successful report", async () => {
  const root = await mkdtemp(
    path.join(os.tmpdir(), "reposhift-fixture-report-"),
  );
  try {
    const prior = '{"previous":"successful receipt"}\n';
    await writeFile(path.join(root, "fixtures.json"), prior);
    await writeFile(
      path.join(root, "docker"),
      `#!/usr/bin/env node
if(process.argv[2]==='image'){ console.log('sha256:'+'a'.repeat(64)); }
else if(process.argv[2]==='run'){ console.error('original compiler diagnostic retained'); process.exitCode=17; }
`,
      { mode: 0o755 },
    );
    const result = spawnSync(
      process.execPath,
      ["--import", "tsx", "scripts/verify-fixtures.ts"],
      {
        cwd: ROOT,
        env: {
          ...process.env,
          PATH: root + path.delimiter + process.env.PATH,
          REPOSHIFT_FIXTURE_REPORT_DIRECTORY: root,
        },
        encoding: "utf8",
        timeout: 30000,
      },
    );
    assert.equal(result.status, 1, result.stderr);
    const receipts = (await readdir(root)).filter((name) =>
      name.startsWith("fixture-controls-"),
    );
    assert.equal(receipts.length, 1);
    const receipt = JSON.parse(
      await readFile(path.join(root, receipts[0]!), "utf8"),
    );
    assert.equal(receipt.state, "FAILED");
    assert.equal(receipt.image, "sha256:" + "a".repeat(64));
    assert.equal(receipt.results[0].build.code, 17);
    assert.match(
      receipt.results[0].build.output,
      /original compiler diagnostic retained/,
    );
    assert.equal(receipt.results[0].visible, null);
    assert.equal(
      await readFile(path.join(root, "fixtures.json"), "utf8"),
      prior,
    );
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});

test("fixture checks still reject false success and invalid original input", () => {
  const valid = { code: 0, output: "" };
  const verification = {
    passed: true,
    forbidden: [],
    migration: true,
    hidden: true,
  };
  assert.throws(() =>
    assertFixtureControl({
      recipe: "test",
      variant: "original",
      build: valid,
      visible: valid,
      verification,
    }),
  );
  assert.throws(() =>
    assertFixtureControl({
      recipe: "test",
      variant: "reference",
      build: valid,
      visible: valid,
      verification: { ...verification, hidden: false, passed: false },
    }),
  );
  assert.throws(
    () =>
      assertFixtureControl({
        recipe: "test",
        variant: "original",
        build: { code: 1, output: "bad original" },
        visible: null,
        verification: { ...verification, passed: false, hidden: false },
      }),
    /must build/,
  );
});

test("public fixture roots are readable independently of the runner UID", async () => {
  const root = await createFixtureDirectory();
  try {
    assert.equal((await stat(root)).mode & 0o777, 0o755);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
