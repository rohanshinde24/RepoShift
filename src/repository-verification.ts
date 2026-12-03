import ts from "typescript";

function containsCall(root: ts.Node, name: string, skipFunctions = false) {
  let found = false;
  const visit = (node: ts.Node) => {
    if (skipFunctions && node !== root && ts.isFunctionLike(node)) return;
    if (ts.isCallExpression(node)) {
      const callee = node.expression;
      if (
        (ts.isIdentifier(callee) && callee.text === name) ||
        (ts.isPropertyAccessExpression(callee) && callee.name.text === name)
      )
        found = true;
    }
    ts.forEachChild(node, visit);
  };
  visit(root);
  return found;
}

// These visible goal checks apply only to the pinned fdir migration.
export function repositoryMigrationDiagnostics(
  files: Record<string, string>,
): string[] {
  const diagnostics: string[] = [];
  const required: Record<string, string[]> = {
    "src/api/functions/walk-directory.ts": ["readdir"],
    "src/api/functions/resolve-symlink.ts": ["realpath", "stat"],
  };
  for (const [path, methods] of Object.entries(required)) {
    if (!files[path]) {
      diagnostics.push(`${path}: required source is missing`);
      continue;
    }
    const source = ts.createSourceFile(
      path,
      files[path],
      ts.ScriptTarget.Latest,
      true,
    );
    const native = new Set<string>();
    const promises = new Set<string>();
    for (const statement of source.statements) {
      if (
        !ts.isImportDeclaration(statement) ||
        !ts.isStringLiteral(statement.moduleSpecifier)
      )
        continue;
      if (
        !statement.importClause?.isTypeOnly &&
        statement.moduleSpecifier.text.startsWith("node:")
      ) {
        diagnostics.push(
          `${path}: preserve the declared runtime compatibility; use the existing fs import`,
        );
      }
      if (
        statement.moduleSpecifier.text !== "fs" ||
        statement.importClause?.isTypeOnly
      )
        continue;
      if (statement.importClause?.name)
        native.add(statement.importClause.name.text);
      const bindings = statement.importClause?.namedBindings;
      if (bindings && ts.isNamespaceImport(bindings))
        native.add(bindings.name.text);
      if (bindings && ts.isNamedImports(bindings)) {
        for (const binding of bindings.elements) {
          if (
            !binding.isTypeOnly &&
            (binding.propertyName?.text ?? binding.name.text) === "promises"
          )
            promises.add(binding.name.text);
        }
      }
    }
    const found = new Set<string>();
    const visit = (node: ts.Node) => {
      if (
        ts.isCallExpression(node) &&
        ts.isPropertyAccessExpression(node.expression)
      ) {
        const call = node.expression;
        const owner = call.expression;
        const method = call.name.text;
        const nativeCall = ts.isIdentifier(owner) && native.has(owner.text);
        const promiseCall =
          (ts.isIdentifier(owner) && promises.has(owner.text)) ||
          (ts.isPropertyAccessExpression(owner) &&
            owner.name.text === "promises" &&
            ts.isIdentifier(owner.expression) &&
            native.has(owner.expression.text));
        if (methods.includes(method)) {
          if (nativeCall)
            diagnostics.push(
              `${path}: replace callback fs.${method} with fs.promises.${method}`,
            );
          if (promiseCall) found.add(method);
        }
      }
      if (
        ts.isVariableDeclaration(node) &&
        ts.isIdentifier(node.name) &&
        ["walkAsync", "resolveSymlinksAsync"].includes(node.name.text) &&
        node.initializer &&
        (ts.isFunctionExpression(node.initializer) ||
          ts.isArrowFunction(node.initializer))
      ) {
        const inspect = (child: ts.Node) => {
          if (
            ts.isTryStatement(child) &&
            child.catchClause &&
            containsCall(child.tryBlock, "callback", true)
          ) {
            diagnostics.push(
              `${path}: do not catch visitor exceptions as filesystem errors; use then(success, onFsError)`,
            );
          }
          if (
            ts.isIfStatement(child) &&
            containsCall(child.expression, "isRecursive") &&
            !containsCall(child.thenStatement, "dequeue", true)
          ) {
            diagnostics.push(
              `${path}: the cycle-detection early return must call queue.dequeue(null, state)`,
            );
          }
          ts.forEachChild(child, inspect);
        };
        inspect(node.initializer);
      }
      ts.forEachChild(node, visit);
    };
    visit(source);
    for (const method of methods) {
      if (!found.has(method))
        diagnostics.push(
          `${path}: call native fs.promises.${method} in the migrated path`,
        );
    }
  }
  return [...new Set(diagnostics)];
}

export function repositoryMigrationAssertions(
  files: Record<string, string>,
): boolean {
  return repositoryMigrationDiagnostics(files).length === 0;
}
