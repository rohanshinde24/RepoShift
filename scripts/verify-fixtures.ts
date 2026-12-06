import { cp, writeFile, rm } from "node:fs/promises";
import path from "node:path";
import assert from "node:assert/strict";
import { recipeIds, recipe, recipePath, reference } from "../src/recipes.js";
import { tree, atomicJson, ROOT, snapshot } from "../src/core.js";
import { check, resolveImage } from "../src/runner.js";
import { randomUUID } from "node:crypto";
import {
  assertFixtureControl,
  createFixtureDirectory,
} from "./fixture-control.js";
import { verify } from "../src/verification.js";
const results: unknown[] = [];
const report = {
  kind: "verifier-validation-not-model-evaluation",
  schemaVersion: 2,
  id: randomUUID(),
  at: new Date().toISOString(),
  image: await resolveImage(),
  state: "RUNNING",
  error: null as string | null,
  results,
};
const reportDirectory =
  process.env.REPOSHIFT_FIXTURE_REPORT_DIRECTORY ??
  path.join(ROOT, "reports/local");
const reportPath = path.join(
  reportDirectory,
  `fixture-controls-${report.id}.json`,
);
async function persist() {
  await atomicJson(reportPath, report);
}
await persist();
try {
  for (const id of recipeIds) {
    const r = await recipe(id);
    for (const variant of [
      "original",
      "reference",
      "incomplete",
      "behavior-bug",
      "forbidden",
    ] as const) {
      const root = await createFixtureDirectory();
      try {
        await cp(path.join(recipePath(id), "base"), root, { recursive: true });
        const before = await tree(root);
        if (variant !== "original")
          for (const [file, source] of Object.entries(await reference(id))) {
            if (variant === "incomplete" && file !== r.seedFiles[0]) continue;
            await writeFile(path.join(root, file), source);
          }
        if (variant === "behavior-bug") {
          const file = r.behaviorBug.file;
          const source = (await tree(root))[file]!;
          assert.ok(
            source.includes(r.behaviorBug.find),
            `${id} behavior-bug target missing`,
          );
          await writeFile(
            path.join(root, file),
            source.replace(r.behaviorBug.find, r.behaviorBug.replace),
          );
        }
        if (variant === "forbidden")
          await writeFile(path.join(root, "cheat.txt"), "forbidden");
        const detail = {
          recipe: id,
          variant,
          sourceHash: snapshot(await tree(root)),
          build: null as { code: number; output: string } | null,
          visible: null as { code: number; output: string } | null,
          verification: null as Awaited<ReturnType<typeof verify>> | null,
        };
        results.push(detail);
        await persist();
        const build = await check(root, id, "build", undefined, report.image);
        detail.build = build;
        await persist();
        const visible =
          build.code === 0
            ? await check(root, id, "visible", undefined, report.image)
            : null;
        detail.visible = visible;
        await persist();
        const verification = await verify(
          root,
          before,
          r,
          undefined,
          report.image,
        );
        detail.verification = verification;
        await persist();
        assertFixtureControl({
          recipe: id,
          variant,
          build,
          visible,
          verification,
        });
        const result = {
          recipe: id,
          variant,
          build: build.code === 0,
          visible: visible?.code === 0,
          ...verification,
        };
        console.log(JSON.stringify(result));
      } finally {
        await rm(root, { recursive: true, force: true });
      }
    }
  }
  report.state = "COMPLETE";
  await persist();
  await atomicJson(path.join(reportDirectory, "fixtures.json"), report);
} catch (error) {
  report.state = "FAILED";
  report.error =
    error instanceof Error ? error.message : "Fixture verification failed";
  await persist();
  console.error(
    `Fixture diagnostics retained: ${path.relative(ROOT, reportPath)}`,
  );
  throw error;
}
