import { readTextFile, writeTextFile } from "./file";

export async function appendLine(name: string, cwd: string, line: string): Promise<string> {
  const file = await readTextFile(name, cwd);
  const data = file.data + line + "\n";
  await writeTextFile({ ...file, data });
  return data;
}
