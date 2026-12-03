import { readFile } from "node:fs/promises";

export async function readJsonFile(fileName: string): Promise<any> {
  const data = await readFile(fileName, "utf8");
  let result: any = null;
  try {
    result = JSON.parse(data);
  } catch {
    throw "Failed to parse JSON content";
  }
  if (result) return result;
  throw "Unknown Error";
}
