import { readFile, writeFile } from "node:fs/promises";
import * as path from "node:path";

export interface TextFile {
  path: string;
  data: string;
}

export async function readTextFile(name: string, cwd: string): Promise<TextFile> {
  const filePath = path.join(cwd, name);
  return { path: filePath, data: await readFile(filePath, "utf8") };
}

export async function writeTextFile(file: TextFile): Promise<void> {
  await writeFile(file.path, file.data);
}
