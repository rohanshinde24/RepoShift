import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { repositoryMigrationDiagnostics } from "../src/repository-verification.js";

const paths = [
  "src/api/functions/walk-directory.ts",
  "src/api/functions/resolve-symlink.ts",
];
const reference = Object.fromEntries(
  paths.map((path) => [
    path,
    readFileSync(
      new URL(
        `../profiles/fdir-fs-promises/reference/${path}`,
        import.meta.url,
      ),
      "utf8",
    ),
  ]),
);
const walker = paths[0]!;
function withBody(body: string) {
  return {
    ...reference,
    [walker]: `import fs from "fs";
const walkAsync = (callback: (...args: unknown[]) => void) => { ${body} };`,
  };
}
const rejection = (files: Record<string, string>) =>
  repositoryMigrationDiagnostics(files).some((message) =>
    message.includes("visitor exceptions"),
  );

for (const [name, body] of Object.entries({
  "direct catch":
    "fs.promises.readdir('.').then(entries => callback(entries)).catch(onError);",
  "later rejection handler":
    "fs.promises.readdir('.').then(entries => callback(entries)).then(undefined, onError);",
  "intermediate chain":
    "fs.promises.readdir('.').then(entries => callback(entries)).then(x => x).catch(onError);",
  "constant promise alias":
    "const result = fs.promises.readdir('.').then(entries => callback(entries)); result.catch(onError);",
  "named handler":
    "const visit = (entries: unknown) => callback(entries); fs.promises.readdir('.').then(visit).catch(onError);",
  "function declaration handler":
    "function visit(entries: unknown) { callback(entries); } fs.promises.readdir('.').then(visit).catch(onError);",
  "callback alias":
    "const visit = callback; fs.promises.readdir('.').then(visit).catch(onError);",
  "parentheses and casts":
    "(fs.promises.readdir('.').then(entries => callback(entries)) as Promise<void>).catch(onError);",
  "computed catch":
    "fs.promises.readdir('.').then(entries => callback(entries))['catch'](onError);",
  "visitor in rejection handler":
    "fs.promises.readdir('.').then(() => {}, () => callback([])).catch(onError);",
  "finally visitor":
    "fs.promises.readdir('.').finally(() => callback([])).catch(onError);",
})) {
  test(`fdir rejects ${name} consuming visitor failures`, () =>
    assert.equal(rejection(withBody(body)), true));
}

for (const [name, body] of Object.entries({
  "same-call rejection handler":
    "fs.promises.readdir('.').then(entries => callback(entries), onError);",
  "named safe handlers":
    "const visit = (entries: unknown) => callback(entries); fs.promises.readdir('.').then(visit, onError);",
  "no rejection handler":
    "fs.promises.readdir('.').then(entries => callback(entries)).then();",
  "undefined catch":
    "fs.promises.readdir('.').then(entries => callback(entries)).catch(undefined);",
  "unrelated catch":
    "fs.promises.readdir('.').then(entries => callback(entries), onError); unrelated.then(() => {}).catch(onError);",
  "text only":
    "fs.promises.readdir('.').then(entries => callback(entries), onError); const text = '.catch(callback)';",
  "cyclic unrelated aliases":
    "const a = b; const b = a; fs.promises.readdir('.').then(entries => callback(entries), onError); a.catch(onError);",
})) {
  test(`fdir keeps ${name} distinct from downstream visitor catches`, () =>
    assert.equal(rejection(withBody(body)), false));
}

test("reviewed fdir reference keeps all migration assertions", () => {
  assert.deepEqual(repositoryMigrationDiagnostics(reference), []);
});
