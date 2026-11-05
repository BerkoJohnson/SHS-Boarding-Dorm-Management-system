// Behavior tests for the offline roll-call queue.
//
// The queue listener must react to the events the bundled htmx actually emits
// and read the payload shape that bundle produces. Run with:
//   node --test static/js

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, describe, it } from "node:test";
import vm from "node:vm";

const SOURCE = readFileSync(new URL("./roll_call_offline.js", import.meta.url), "utf8");

const ENTRY_ID = "b6ff8d85-e538-471f-8afb-ca6381b0691d";
const ENTRY_URL = `/operations/roll-call/entry/${ENTRY_ID}/`;

function makeClassList() {
  const removed = [];
  const added = [];
  return { removed, added, remove: (...c) => removed.push(...c), add: (...c) => added.push(...c) };
}

function loadScript() {
  const listeners = new Map();
  const storage = new Map();
  const target = { id: `entry-row-${ENTRY_ID}`, classList: makeClassList() };

  const sandbox = {
    document: {
      addEventListener: (type, handler) => {
        if (!listeners.has(type)) listeners.set(type, []);
        listeners.get(type).push(handler);
      },
      getElementById: (id) => (id === `entry-row-${ENTRY_ID}` ? target : null),
      querySelector: () => null,
      cookie: "csrftoken=test-token",
      createElement: () => ({ classList: makeClassList(), dataset: {} }),
    },
    localStorage: {
      getItem: (key) => (storage.has(key) ? storage.get(key) : null),
      setItem: (key, value) => storage.set(key, String(value)),
    },
    navigator: { onLine: false },
    fetch: () => {
      throw new Error("flushQueue should not reach the network while offline");
    },
    setInterval: () => 0,
    setTimeout: () => 0,
    console,
    crypto: { randomUUID: () => "11111111-2222-3333-4444-555555555555" },
  };
  sandbox.window = {
    addEventListener: sandbox.document.addEventListener,
  };
  sandbox.globalThis = sandbox;

  vm.createContext(sandbox);
  vm.runInContext(SOURCE, sandbox);

  const dispatch = (type, detail) => {
    for (const handler of listeners.get(type) ?? []) {
      handler({ detail });
    }
  };
  const queue = () => JSON.parse(storage.get("eden_roll_call_offline_queue") ?? "[]");

  return { dispatch, queue, storage, target, listeners };
}

function networkErrorDetail(action = ENTRY_URL, status = "Present") {
  return {
    ctx: {
      sourceElement: { id: "entry-form" },
      request: {
        action,
        method: "POST",
        headers: {},
        body: new URLSearchParams(status ? { status } : {}),
      },
      target: { id: `entry-row-${ENTRY_ID}`, classList: makeClassList() },
      status: "error: TypeError: Failed to fetch",
    },
    error: new TypeError("Failed to fetch"),
  };
}

describe("roll call offline queue", () => {
  let env;

  beforeEach(() => {
    env = loadScript();
  });

  it("saves an attendance mark when the bundled htmx reports a network error", () => {
    const { dispatch, queue } = env;

    dispatch("htmx:error", networkErrorDetail());

    const saved = queue();
    assert.equal(saved.length, 1);
    assert.equal(saved[0].entryId, ENTRY_ID);
    assert.equal(saved[0].status, "Present");
    assert.equal(saved[0].url, ENTRY_URL);
    assert.ok(saved[0].idempotencyKey, "replays need a stable idempotency key");
  });

  it("marks the row with the optimistic colour for the saved status", () => {
    const detail = networkErrorDetail(ENTRY_URL, "Absent");

    env.dispatch("htmx:error", detail);

    assert.ok(detail.ctx.target.classList.added.includes("bg-rose-50/30"));
  });

  it("keeps only the newest mark for an attendance row", () => {
    const { dispatch, queue } = env;

    dispatch("htmx:error", networkErrorDetail(ENTRY_URL, "Present"));
    dispatch("htmx:error", networkErrorDetail(ENTRY_URL, "Absent"));

    const saved = queue();
    assert.equal(saved.length, 1);
    assert.equal(saved[0].status, "Absent");
  });

  it("ignores network errors from requests that are not attendance marks", () => {
    const { dispatch, queue } = env;

    dispatch("htmx:error", networkErrorDetail("/operations/gate/log/", "Present"));

    assert.deepEqual(queue(), []);
  });

  it("does not queue a mark when the server answered with an error status", () => {
    const { dispatch, queue } = env;

    // A 4xx/5xx response means the server has the record, so replaying it
    // later would double-apply the mark.
    dispatch("htmx:response:error", {
      ctx: {
        request: { action: ENTRY_URL, method: "POST", headers: {}, body: new URLSearchParams({ status: "Present" }) },
        response: { status: 500, headers: {}, raw: {} },
        target: { id: `entry-row-${ENTRY_ID}`, classList: makeClassList() },
      },
    });

    assert.deepEqual(queue(), []);
  });
});
