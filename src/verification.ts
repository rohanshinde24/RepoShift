import ts from "typescript";
import { repositoryMigrationAssertions } from "./repository-verification.js";
import { tree } from "./core.js";
import { forbiddenChanges } from "./patch.js";
import { check } from "./runner.js";
import type { Recipe } from "./recipes.js";
export function migrationAssertions(
  files: Record<string, string>,
  recipe: Recipe,
): boolean {
  if (recipe.family === "fs-repository-promises") {
    return repositoryMigrationAssertions(files);
  }
  const sources = Object.entries(files)
    .filter(([f]) => f.startsWith("src/") && f.endsWith(".ts"))
    .map(([f, s]) => ts.createSourceFile(f, s, ts.ScriptTarget.Latest, true));
  let forbidden = false,
    targetImports = 0,
    targetCalls = 0;
  for (const source of sources) {
    const promiseFunctions = new Set<string>();
    const promiseNamespaces = new Set<string>();
    if (recipe.family === "fs-native-promises") {
      for (const statement of source.statements) {
        if (
          !ts.isImportDeclaration(statement) ||
          !ts.isStringLiteral(statement.moduleSpecifier)
        )
          continue;
        if (
          !["node:fs/promises", "fs/promises"].includes(
            statement.moduleSpecifier.text,
          )
        )
          continue;
        const bindings = statement.importClause?.namedBindings;
        if (bindings && ts.isNamedImports(bindings)) {
          for (const binding of bindings.elements) {
            if (
              ["readFile", "writeFile"].includes(
                binding.propertyName?.text ?? binding.name.text,
              )
            )
              promiseFunctions.add(binding.name.text);
          }
        } else if (bindings && ts.isNamespaceImport(bindings)) {
          promiseNamespaces.add(bindings.name.text);
        }
      }
    }
    const visit = (node: ts.Node) => {
      if (ts.isStringLiteral(node)) {
        if (recipe.family === "sdk-options") {
          if (node.text.includes("sdk-v1")) forbidden = true;
          if (node.text.endsWith("sdk-v2")) targetImports++;
        } else if (recipe.family === "fs-native-promises") {
          if (["fs", "node:fs"].includes(node.text)) forbidden = true;
          if (
            ts.isImportDeclaration(node.parent) &&
            node.parent.moduleSpecifier === node &&
            ["node:fs/promises", "fs/promises"].includes(node.text)
          )
            targetImports++;
        } else {
          if (["fs", "node:fs"].includes(node.text)) forbidden = true;
          if (["node:fs/promises", "fs/promises"].includes(node.text))
            targetImports++;
        }
      }
      if (ts.isCallExpression(node) && ts.isIdentifier(node.expression)) {
        if (
          recipe.family === "fs-native-promises" &&
          node.expression.text === "require"
        )
          forbidden = true;
        if (
          recipe.family === "sdk-options" &&
          node.expression.text === "quote"
        ) {
          if (
            node.arguments.length !== 1 ||
            !ts.isObjectLiteralExpression(node.arguments[0]!)
          )
            forbidden = true;
          else targetCalls++;
        }
        if (
          recipe.family === "fs-promises" &&
          node.expression.text === "readText"
        ) {
          if (node.arguments.length !== 1) forbidden = true;
          else targetCalls++;
        }
      }
      if (recipe.family === "fs-native-promises" && ts.isCallExpression(node)) {
        const callee = node.expression;
        const name = ts.isIdentifier(callee)
          ? callee.text
          : ts.isPropertyAccessExpression(callee)
            ? callee.name.text
            : null;
        if (name === "readFile" || name === "writeFile") {
          const fromPromises = ts.isIdentifier(callee)
            ? promiseFunctions.has(callee.text)
            : ts.isPropertyAccessExpression(callee) &&
              ts.isIdentifier(callee.expression) &&
              promiseNamespaces.has(callee.expression.text);
          if (
            !fromPromises ||
            node.arguments.length > (name === "readFile" ? 2 : 3)
          )
            forbidden = true;
          else targetCalls++;
        }
      }
      ts.forEachChild(node, visit);
    };
    visit(source);
  }
  return !forbidden && targetImports > 0 && targetCalls > 0;
}
export async function verify(
  root: string,
  before: Record<string, string>,
  recipe: Recipe,
  signal?: AbortSignal,
  image?: string,
) {
  const after = await tree(root);
  const forbidden = forbiddenChanges(before, after, recipe.allowedFiles);
  const migration = migrationAssertions(after, recipe);
  // Hidden output is intentionally never returned to the orchestration/model layer.
  const hidden =
    forbidden.length === 0 && migration
      ? (await check(root, recipe.id, "hidden", signal, image)).code === 0
      : false;
  return {
    passed: forbidden.length === 0 && migration && hidden,
    forbidden,
    migration,
    hidden,
  };
}
