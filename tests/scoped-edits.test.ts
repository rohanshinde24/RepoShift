import test from "node:test";
import assert from "node:assert/strict";
import { describeScope, materializeScope } from "../src/scoped-edits.js";
import { hash } from "../src/core.js";

const file = "src/traverse.ts";
const source =
  '// 🧭 non-BMP prefix\r\nimport fs from "fs";\r\nconst walkAsync = (state: string) => { return state; };\r\nconst walkSync = () => fs.readdirSync(".");\r\n';
const files = { [file]: source };
const targets = { [file]: "walkAsync" };
function edit(content = '(state: string) => { return state + "🧭"; }') {
  const scope = describeScope(files, targets);
  return {
    path: file,
    symbol: "walkAsync",
    expected_hash: scope.targets[0]!.expressionHash,
    content,
  };
}

test("scoped edits preserve exact UTF-8 surrounding bytes and CRLF using JS offsets", () => {
  const scope = describeScope(files, targets);
  const result = materializeScope(files, targets, scope, [edit()]);
  const original = scope.targets[0]!.expression;
  assert.equal(
    result.edits[0]!.content,
    source.replace(original, edit().content),
  );
  assert.equal(
    result.edits[0]!.content.split("\r\n").length,
    source.split("\r\n").length,
  );
  assert.equal(scope.targets[0]!.fileHash, hash(Buffer.from(source, "utf8")));
  assert.equal(
    result.edits[0]!.content.includes(
      'const walkSync = () => fs.readdirSync(".");',
    ),
    true,
  );
});

test("both full-module and expression identities reject stale inputs", () => {
  const scope = describeScope(files, targets);
  assert.throws(
    () =>
      materializeScope(
        { [file]: source + "// changed outside scope\n" },
        targets,
        scope,
        [edit()],
      ),
    /Stale/,
  );
  assert.throws(
    () =>
      materializeScope(files, targets, scope, [
        { ...edit(), expected_hash: "0".repeat(64) },
      ]),
    /stale/,
  );
  assert.throws(
    () =>
      materializeScope(files, targets, scope, [
        { ...edit(), symbol: "walkSync" },
      ]),
    /Forbidden/,
  );
  assert.throws(
    () =>
      materializeScope(files, targets, scope, [
        { ...edit(), path: "../outside.ts" },
      ]),
    /Forbidden/,
  );
  assert.throws(
    () => materializeScope(files, targets, scope, [edit(), edit()]),
    /Invalid/,
  );
});

for (const [name, content] of Object.entries({
  "whole module": source,
  "extra declaration": "(state: string) => {}; const injected = 1;",
  "trailing comment": "(state: string) => {} // hide following source",
  "unterminated comment": "(state: string) => {} /*",
  "malformed syntax": "(state: string) => {",
  "changed parameter": "(renamed: string) => {}",
  "changed function kind": "function(state: string) {}",
  "changed arrow body kind": "(state: string) => state",
  "async function": "async (state: string) => {}",
  "await in ordinary function": "(state: string) => { await work(); }",
  "nested async helper":
    "(state: string) => { const helper = async () => {}; }",
  "nested generator": "(state: string) => { function* helper() {} }",
  "shadowed target": "(state: string) => { const walkAsync = 7; }",
  NUL: "(state: string) => { /*\0*/ }",
  "unpaired surrogate": '(state: string) => { return "\ud800"; }',
})) {
  test(`scoped edit rejects ${name}`, () => {
    assert.throws(() =>
      materializeScope(files, targets, describeScope(files, targets), [
        edit(content),
      ]),
    );
  });
}

for (const [name, text] of Object.entries({
  absent: "const another = () => {};",
  ambiguous: "const walkAsync = () => {}; const walkAsync = () => {};",
  shadowed: "const walkAsync = (walkAsync: string) => {};",
  nested: "function outer() { const walkAsync = () => {}; }",
  mutable: "let walkAsync = () => {};",
  compound: "const walkAsync = () => {}, other = 1;",
  "named function": "const walkAsync = function walkAsync() {};",
})) {
  test(`scope discovery rejects ${name} host targets`, () => {
    assert.throws(() => describeScope({ [file]: text }, targets));
  });
}

test("extra response fields cannot choose ranges or policy", () => {
  const scope = describeScope(files, targets);
  assert.throws(
    () =>
      materializeScope(files, targets, scope, [
        { ...edit(), start: 0 } as ReturnType<typeof edit>,
      ]),
    /schema/,
  );
  assert.throws(
    () => describeScope(files, { "../outside.ts": "walkAsync" }),
    /identity/,
  );
});

test("disjoint owned module expressions are independently materialized without mutating input", () => {
  const path = "src/resolve.ts";
  const input = {
    ...files,
    [path]:
      "const resolveAsync = function(path: string) { return path; };\nconst sync = 1;\n",
  };
  const policy = { ...targets, [path]: "resolveAsync" };
  const scope = describeScope(input, policy);
  const edits = scope.targets.map((t) => ({
    path: t.path,
    symbol: t.symbol,
    expected_hash: t.expressionHash,
    content: t.expression.replace("return ", "/* scoped */ return "),
  }));
  const result = materializeScope(input, policy, scope, edits);
  assert.equal(result.edits.length, 2);
  assert.equal(input[file], source);
  assert.equal(result.operations.length, 2);
});
