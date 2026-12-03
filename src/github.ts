/** Legacy execution is local-only. The Python publisher owns verified PR delivery. */
export async function publish(...request: unknown[]): Promise<never> {
  void request;
  throw new Error(
    "Legacy publication is disabled; use the Python workflow for verified PR delivery",
  );
}
