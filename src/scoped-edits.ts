import ts from "typescript";
import { hash } from "./core.js";

export interface ExpressionScope {
  path: string;
  symbol: string;
  fileHash: string;
  expressionHash: string;
  expression: string;
}
export interface ScopeReceipt {
  schemaVersion: 1;
  targets: ExpressionScope[];
}
export interface ExpressionEdit {
  path: string;
  symbol: string;
  expected_hash: string;
  content: string;
}

function parse(file: string, text: string) {
  if (
    typeof text !== "string" ||
    text.includes("\0") ||
    Buffer.from(text, "utf8").toString("utf8") !== text
  )
    throw new Error("Invalid scoped source encoding");
  const source = ts.createSourceFile(file, text, ts.ScriptTarget.ES2022, true);
  const host: ts.CompilerHost = {
    getSourceFile: (name) => (name === file ? source : undefined),
    getDefaultLibFileName: () => "",
    writeFile: () => {},
    getCurrentDirectory: () => "",
    getDirectories: () => [],
    fileExists: (name) => name === file,
    readFile: (name) => (name === file ? text : undefined),
    getCanonicalFileName: (name) => name,
    useCaseSensitiveFileNames: () => true,
    getNewLine: () => "\n",
  };
  const program = ts.createProgram(
    [file],
    { noLib: true, noResolve: true, target: ts.ScriptTarget.ES2022 },
    host,
  );
  if (program.getSyntacticDiagnostics(source).length)
    throw new Error("Invalid TypeScript syntax in scoped source");
  return source;
}

function declares(node: ts.Node): node is ts.NamedDeclaration {
  return (
    ts.isVariableDeclaration(node) ||
    ts.isParameter(node) ||
    ts.isBindingElement(node) ||
    ts.isFunctionDeclaration(node) ||
    ts.isFunctionExpression(node) ||
    ts.isClassDeclaration(node) ||
    ts.isClassExpression(node) ||
    ts.isTypeAliasDeclaration(node) ||
    ts.isInterfaceDeclaration(node) ||
    ts.isEnumDeclaration(node) ||
    ts.isTypeParameterDeclaration(node) ||
    ts.isImportSpecifier(node) ||
    ts.isImportClause(node) ||
    ts.isNamespaceImport(node)
  );
}

type FunctionExpression = ts.FunctionExpression | ts.ArrowFunction;
function target(source: ts.SourceFile, name: string): FunctionExpression {
  const declarations: ts.NamedDeclaration[] = [];
  const visit = (node: ts.Node) => {
    if (
      declares(node) &&
      node.name &&
      ts.isIdentifier(node.name) &&
      node.name.text === name
    )
      declarations.push(node);
    ts.forEachChild(node, visit);
  };
  visit(source);
  const declaration = declarations[0];
  if (
    declarations.length !== 1 ||
    !declaration ||
    !ts.isVariableDeclaration(declaration) ||
    !ts.isVariableDeclarationList(declaration.parent) ||
    !(declaration.parent.flags & ts.NodeFlags.Const) ||
    declaration.parent.declarations.length !== 1 ||
    !ts.isVariableStatement(declaration.parent.parent) ||
    declaration.parent.parent.parent !== source ||
    !declaration.initializer ||
    (!ts.isFunctionExpression(declaration.initializer) &&
      !ts.isArrowFunction(declaration.initializer))
  )
    throw new Error(
      "Scoped target must be a unique unshadowed top-level const function",
    );
  return declaration.initializer;
}

function shape(node: FunctionExpression, source: ts.SourceFile) {
  return JSON.stringify({
    kind: node.kind,
    bodyKind: node.body.kind,
    name: ts.isFunctionExpression(node)
      ? node.name?.getText(source)
      : undefined,
    parameters: node.parameters.map((p) => p.getText(source)),
    typeParameters: node.typeParameters?.map((p) => p.getText(source)),
    type: node.type?.getText(source),
  });
}

function ordinary(node: ts.Node) {
  const visit = (child: ts.Node) => {
    if (
      ts.isAwaitExpression(child) ||
      ts.isYieldExpression(child) ||
      (ts.canHaveModifiers(child) &&
        ts
          .getModifiers(child)
          ?.some((m) => m.kind === ts.SyntaxKind.AsyncKeyword)) ||
      (ts.isFunctionLike(child) &&
        "asteriskToken" in child &&
        child.asteriskToken)
    )
      throw new Error(
        "Scoped replacement must preserve ordinary synchronous function shape",
      );
    ts.forEachChild(child, visit);
  };
  visit(node);
}

export function describeScope(
  files: Record<string, string>,
  targets: Record<string, string>,
): ScopeReceipt {
  const paths = Object.keys(targets).sort();
  if (!paths.length || paths.length > 20) throw new Error("Invalid scope size");
  return {
    schemaVersion: 1,
    targets: paths.map((path) => {
      if (
        !/^[\w./-]+\.ts$/.test(path) ||
        path.startsWith("/") ||
        path
          .split("/")
          .some((part) => !part || part === "." || part === "..") ||
        !/^[A-Za-z_$][\w$]*$/.test(targets[path]!) ||
        !Object.hasOwn(files, path)
      )
        throw new Error("Invalid scoped target identity");
      const source = parse(path, files[path]!);
      const expression = target(source, targets[path]!);
      ordinary(expression);
      const content = expression.getText(source);
      return {
        path,
        symbol: targets[path]!,
        fileHash: hash(files[path]!),
        expressionHash: hash(content),
        expression: content,
      };
    }),
  };
}

export function materializeScope(
  files: Record<string, string>,
  targets: Record<string, string>,
  expected: ScopeReceipt,
  edits: ExpressionEdit[],
) {
  const current = describeScope(files, targets);
  if (JSON.stringify(current) !== JSON.stringify(expected))
    throw new Error("Stale expression scope");
  if (!Array.isArray(edits) || edits.length > current.targets.length)
    throw new Error("Invalid expression edits");
  const seen = new Set<string>();
  const operations: unknown[] = [];
  const replacements = edits.map((edit) => {
    if (
      !edit ||
      Object.keys(edit).sort().join(",") !== "content,expected_hash,path,symbol"
    )
      throw new Error("Invalid expression edit schema");
    const scope = current.targets.find((t) => t.path === edit.path);
    if (
      !scope ||
      seen.has(edit.path) ||
      scope.symbol !== edit.symbol ||
      scope.expressionHash !== edit.expected_hash ||
      typeof edit.content !== "string" ||
      edit.content.length > 64000
    )
      throw new Error("Forbidden or stale expression edit");
    seen.add(edit.path);
    const content = edit.content.trim();
    const wrapper = parse(
      "replacement.ts",
      `const __replacement__ = ${content}\n;`,
    );
    const replacement = target(wrapper, "__replacement__");
    if (
      wrapper.statements.length !== 1 ||
      replacement.getText(wrapper) !== content
    )
      throw new Error(
        "Replacement must contain exactly one function expression",
      );
    const source = parse(edit.path, files[edit.path]!);
    const original = target(source, scope.symbol);
    if (shape(original, source) !== shape(replacement, wrapper))
      throw new Error("Scoped function signature changed");
    ordinary(replacement);
    const prefix = files[edit.path]!.slice(0, original.getStart(source));
    const suffix = files[edit.path]!.slice(original.end);
    const materialized = prefix + content + suffix;
    // Reparse the assembled module: comments/tokens must not escape the expression.
    const assembled = parse(edit.path, materialized);
    const resulting = target(assembled, scope.symbol);
    if (resulting.getText(assembled) !== content)
      throw new Error("Replacement escaped its expression boundary");
    operations.push({
      path: edit.path,
      symbol: scope.symbol,
      fileHash: scope.fileHash,
      expressionHash: scope.expressionHash,
      appliedExpressionHash: hash(content),
      protectedHash: hash(prefix + "\0" + suffix),
      resultFileHash: hash(materialized),
    });
    return { path: edit.path, content: materialized };
  });
  return { edits: replacements, operations };
}
