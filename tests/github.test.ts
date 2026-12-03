import test from "node:test";
import assert from "node:assert/strict";
import { publish } from "../src/github.js";

test("legacy publication is disabled before any remote request", async () => {
  const fetch = globalThis.fetch;
  let calls = 0;
  globalThis.fetch = async () => {
    calls++;
    throw new Error("Legacy publication must never contact GitHub");
  };
  try {
    await assert.rejects(
      publish(
        "id",
        "sdk-options",
        { "source.ts": "before" },
        { "source.ts": "after" },
        new AbortController().signal,
      ),
      /Legacy publication is disabled/,
    );
    assert.equal(calls, 0);
  } finally {
    globalThis.fetch = fetch;
  }
});
