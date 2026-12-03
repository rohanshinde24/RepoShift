/** Test-only separate-process client for the real legacy store/queue/workflow. */
import { readFileSync } from "node:fs";
import { Store } from "../../src/store.js";
import { TaskQueue } from "../../src/task-queue.js";
import { execute } from "../../src/workflow.js";

const request = JSON.parse(readFileSync(0, "utf8"));
const store = new Store();
const queue = new TaskQueue(store);
try {
  let result: unknown;
  switch (request.action) {
    case "init":
      await store.init();
      result = (await store.pool.query("SELECT current_schema() AS schema"))
        .rows[0];
      break;
    case "submit":
      result = await store.submit(request.input, request.key);
      break;
    case "get":
      result = await store.get(request.id);
      break;
    case "claim":
      result = await store.claim(request.owner ?? "legacy-test", request.id);
      break;
    case "save":
      result = await store.save(request.run, request.state);
      break;
    case "heartbeat":
      result = await store.heartbeat(request.run);
      break;
    case "cancel":
      result = await store.cancel(request.id);
      break;
    case "artifact":
      result = await store.artifact(request.run, "forbidden", "bad");
      break;
    case "enqueue":
      result = await queue.enqueue(request.run, "migration", request.payload);
      break;
    case "claim-task":
      result = await queue.claim(request.id, "legacy-task-test");
      break;
    case "heartbeat-task":
      result = await queue.heartbeat(request.task);
      break;
    case "finish-task":
      result = await queue.finish(request.task, request.patch);
      break;
    case "reserve":
      result = await store.reserveModelCall(
        request.run.id,
        request.run.fence,
        100,
        {
          id: request.task.id,
          fence: request.task.fence,
          owner: request.task.lease_owner,
        },
      );
      break;
    case "complete":
      result = await store.completeModelCall(request.id, request.usage);
      break;
    case "execute":
      result = await execute(store, request.run);
      break;
    default:
      throw new Error("Unknown test operation");
  }
  console.log(JSON.stringify({ ok: true, result: result ?? null }));
} catch (error) {
  console.log(JSON.stringify({ ok: false, error: String(error) }));
} finally {
  await store.close();
}
