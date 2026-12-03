import { readTextFile } from "./file";

export async function preview(path: string): Promise<string> {
  return (await readTextFile(path)).trim();
}
