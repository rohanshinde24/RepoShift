import assert from "node:assert/strict";
import { chmod, mkdtemp } from "node:fs/promises";
import path from "node:path";
import os from "node:os";

export async function createFixtureDirectory() {
  const root = await mkdtemp(path.join(os.tmpdir(), "reposhift-fixture-"));
  // Only reviewed public fixtures enter this directory. Linux bind mounts retain
  // host ownership, so the non-root container must not depend on host UID 1000.
  await chmod(root, 0o755);
  return root;
}

export interface FixtureControl {
  recipe: string;
  variant: string;
  build: { code: number; output: string };
  visible: { code: number; output: string } | null;
  verification: {
    passed: boolean;
    forbidden: string[];
    migration: boolean;
    hidden: boolean;
  } | null;
}

export function assertFixtureControl(result: FixtureControl) {
  const { recipe, variant, build, visible, verification } = result;
  assert.equal(
    build.code === 0 && visible?.code === 0 && verification?.passed === true,
    variant === "reference",
    `${recipe}/${variant}`,
  );
  if (["original", "reference", "behavior-bug"].includes(variant)) {
    assert.equal(build.code, 0, `${recipe}/${variant} must build`);
    assert.equal(
      visible?.code,
      0,
      `${recipe}/${variant} must pass visible tests`,
    );
  }
}
