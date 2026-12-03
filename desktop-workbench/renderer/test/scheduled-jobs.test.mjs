import assert from "node:assert/strict";
import test from "node:test";
import { registerHooks } from "node:module";
import { JSDOM } from "jsdom";
import { registerSource } from "./helpers/onboarding-source.mjs";

const dom = new JSDOM('<div id="root"></div>', {
  url: "https://test.example/",
});
for (const name of [
  "window",
  "document",
  "navigator",
  "HTMLElement",
  "Element",
  "Node",
  "Event",
])
  Object.defineProperty(globalThis, name, {
    configurable: true,
    value: dom.window[name],
  });
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const { act, createElement: h } = await import("react");
const { createRoot } = await import("react-dom/client");
let opened;
globalThis.scheduledWorkspace = {
  sessions: [{ id: "s", title: "Session", archived: false }],
  projects: [],
  runtimes: [],
  openSession: (id) => {
    opened = id;
  },
};
const source = registerSource();
const hook = registerHooks({
  load(url, ctx, next) {
    if (url.endsWith("/workspace-context.tsx"))
      return {
        format: "module",
        shortCircuit: true,
        source: "export const useWorkspace=()=>globalThis.scheduledWorkspace",
      };
    return next(url, ctx);
  },
});
const { ScheduledJobs, SessionStuckNotice } =
  await import("../src/components/scheduled-jobs.tsx");
const { apiClient } = await import("../src/lib/api/index.ts");
hook.deregister();
source.deregister();

test("schedule types, timezone, next run and unknown execution are visible with explicit offline state", async (t) => {
  const root = createRoot(document.getElementById("root"));
  const original = apiClient.get;
  apiClient.get = async (path) =>
    path === "/scheduled-jobs"
      ? {
          jobs: [
            {
              id: "j",
              content: "work",
              enabled: true,
              nextRunAt: "2026-12-04T01:00:00Z",
              schedule: { timezone: "Asia/Shanghai" },
              occurrences: [
                {
                  id: "o",
                  scheduledAt: "2026-12-03T01:00:00Z",
                  state: "outcome_unknown",
                  sessionId: "s",
                },
              ],
            },
          ],
        }
      : {
          runtimes: [
            {
              connectorId: "c",
              runtimeId: "r",
              name: "Codex",
              online: false,
              lastHeartbeatAt: null,
            },
          ],
          sessions: [{ sessionId: "s", suspectedStuck: true }],
        };
  try {
    await act(async () =>
      root.render(h(ScheduledJobs, { token: "t", close() {} })),
    );
    const text = document.body.textContent;
    for (const label of [
      "一次性",
      "每天",
      "每周",
      "自定义间隔",
      "Asia/Shanghai",
      "2026年12月4日",
      "执行结果待核查",
      "离线",
      "疑似卡住",
    ])
      assert.ok(text.includes(label), label);
    const button = [...document.querySelectorAll("button")].find(
      (b) => b.textContent === "查看会话",
    );
    await act(() => button.click());
    assert.equal(opened, "s");
    assert.ok(document.querySelector(".border-red-600"));
  } finally {
    await act(() => root.unmount());
    apiClient.get = original;
  }
});

test("stuck warning follows server event recovery", async () => {
  const root = createRoot(document.getElementById("root"));
  const original = apiClient.get;
  let stuck = true;
  apiClient.get = async () => ({
    runtimes: [],
    sessions: [{ sessionId: "s", suspectedStuck: stuck }],
  });
  try {
    await act(async () =>
      root.render(h(SessionStuckNotice, { token: "t", sessionId: "s" })),
    );
    assert.match(document.body.textContent, /疑似卡住/);
    stuck = false;
    await act(async () =>
      root.render(
        h(SessionStuckNotice, { token: "new-token", sessionId: "s" }),
      ),
    );
    assert.equal(document.body.textContent, "");
  } finally {
    await act(() => root.unmount());
    apiClient.get = original;
  }
});
