import type { Run } from "./store.js";

export const ENGINE = "typescript-legacy";
export const PROTOCOL_VERSION = 1;
export const DEFAULT_SCHEMA = "reposhift_legacy_ts_v1";
export const OWN_RUN = `engine='${ENGINE}' AND protocol_version=${PROTOCOL_VERSION}`;

export function legacyConnection(url: string) {
  const parsed = new URL(url);
  const options = parsed.searchParams.get("options") ?? "";
  const defaultSchema = !/(?:^|\s)(?:-c\s*|--)?search_path(?:=|\s)/.test(
    options,
  );
  if (defaultSchema)
    parsed.searchParams.set(
      "options",
      options + ` -c search_path=${DEFAULT_SCHEMA}`,
    );
  return { url: parsed.toString(), defaultSchema };
}

export function assertCompatible(run: Run | undefined): asserts run is Run {
  if (
    !run ||
    run.engine !== ENGINE ||
    run.protocol_version !== PROTOCOL_VERSION
  )
    throw new Error(
      "Job engine/protocol mismatch; automatic adoption or cross-version resume is forbidden",
    );
}
