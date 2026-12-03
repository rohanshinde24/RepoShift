import { readJsonFile } from "./file";

export async function title(path: string): Promise<string> {
  const value = await readJsonFile(path);
  return String(value.title);
}
