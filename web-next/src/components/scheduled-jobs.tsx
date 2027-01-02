"use client";
import { AiChoiceCard } from "@/components/ai-choice-card";
import { ProjectEditorDialog } from "@/components/sidebar/project-editor-dialog";
import * as React from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { apiClient } from "@/lib/api";
import { useWorkspace } from "@/components/workspace-context";
import { effortDisplayName } from "@/components/session/catalog-selection";

type Occurrence = {
  id: string;
  state: string;
  sessionId?: string;
  scheduledAt: string;
  error?: string;
};
type Job = {
  sessionId?: string;
  projectId?: string;
  runtimeId?: string;
  id: string;
  content: string;
  enabled: boolean;
  nextRunAt: string | null;
  schedule: { timezone: string };
  occurrences: Occurrence[];
};
type Health = {
  connectors?: {
    connectorId: string;
    name: string;
    online: boolean;
    lastHeartbeatAt: string | null;
  }[];
  runtimes: {
    connectorId: string;
    runtimeId: string;
    name: string;
    online: boolean;
    lastHeartbeatAt: string | null;
  }[];
  sessions: { sessionId: string; suspectedStuck: boolean }[];
};
const labels: Record<string, string> = {
  pending: "等待执行",
  waiting_runtime: "等待运行时",
  waiting_recovery: "等待恢复确认",
  dispatching: "正在派发",
  outcome_unknown: "执行结果待核查",
  succeeded: "已派发",
  skipped: "已跳过",
  failed: "失败",
  skip_notice_pending: "已跳过，正在记录",
};

export function ScheduledJobs({
  token,
  close,
}: {
  token: string;
  close: () => void;
}) {
  const { sessions, projects, runtimes, openSession, connectors, createProject, updateProject } = useWorkspace();
  const [adding, setAdding] = React.useState(false);
  const [jobs, setJobs] = React.useState<Job[]>([]),
    [health, setHealth] = React.useState<Health>();
  const [target, setTarget] = React.useState("session"),
    [session, setSession] = React.useState(""),
    [project, setProject] = React.useState(""),
    [runtime, setRuntime] = React.useState("");
  const [content, setContent] = React.useState(""),
    [kind, setKind] = React.useState("once"),
    [start, setStart] = React.useState(""),
    [zone, setZone] = React.useState("Asia/Shanghai"),
    [interval, setIntervalSeconds] = React.useState("3600"),
    [weekday, setWeekday] = React.useState("0"),
    [selections, setSelections] = React.useState("{}");
  const [models, setModels] = React.useState<{ id: string; label: string }[]>(
    [],
  );
  const connectorId = projects.find((p) => p.id === project)?.connectorId;
  React.useEffect(() => {
    let active = true;
    setModels([]);
    setSelections("{}");
    if (connectorId && runtime)
      void apiClient
        .get<{
          catalog: {
            models: {
              selectionId: string | null;
              displayName: string;
              reasoningItems: {
                id: string;
                selectionId: string | null;
                displayName: string;
              }[];
            }[];
          };
        }>(
          "/connectors/" +
            encodeURIComponent(connectorId) +
            "/runtimes/" +
            encodeURIComponent(runtime) +
            "/catalogs/model",
          { token },
        )
        .then((r) => {
          if (active)
            setModels(
              r.catalog.models.flatMap((m) =>
                m.reasoningItems.length
                  ? m.reasoningItems.flatMap((e) =>
                      e.selectionId
                        ? [
                            {
                              id: e.selectionId,
                              label: m.displayName + " · " + effortDisplayName(e.id, e.displayName),
                            },
                          ]
                        : [],
                    )
                  : m.selectionId
                    ? [{ id: m.selectionId, label: m.displayName }]
                    : [],
              ),
            );
        })
        .catch((e) => {
          if (active) setError(String(e));
        });
    return () => {
      active = false;
    };
  }, [connectorId, runtime, token]);
  const [error, setError] = React.useState(""),
    [busy, setBusy] = React.useState(false);
  React.useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("scheduledJob");
    if (id && jobs.length)
      document
        .getElementById("scheduled-job-" + id)
        ?.scrollIntoView({ block: "center" });
  }, [jobs]);
  const generation = React.useRef(0);
  const refresh = React.useCallback(async () => {
    const turn = generation.current;
    const [rows, alive] = await Promise.all([
      apiClient.get<{ jobs: Job[] }>("/scheduled-jobs", { token }),
      apiClient.get<Health>("/runtime-health", { token }),
    ]);
    if (turn === generation.current) {
      setJobs(rows.jobs);
      setHealth(alive);
    }
  }, [token]);
  React.useEffect(() => {
    generation.current++;
    let active = true;
    const read = () => {
      if (active)
        void refresh().catch((e) => {
          if (active) setError(String(e));
        });
    };
    read();
    const timer = window.setInterval(read, 15000);
    return () => {
      active = false;
      generation.current++;
      window.clearInterval(timer);
    };
  }, [refresh]);
  async function run(action: () => Promise<unknown>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await action();
      await refresh();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="flex-1 overflow-auto p-4 space-y-4">
      <button onClick={close}>返回</button>
      <h1 className="text-xl">定时任务与运行时</h1>
      <p>
        错过触发时间后 1
        小时内补跑一次，超过则跳过并记录。执行结果未知时等待核查。
      </p>
      {error && <p role="alert">{error}</p>}
      <form
        className="grid max-w-xl gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void run(async () => {
            const body = {
              content,
              schedule: {
                kind,
                timezone: zone,
                startsAt: start,
                ...(kind === "weekly" ? { weekday: Number(weekday) } : {}),
                ...(kind === "interval"
                  ? { intervalSeconds: Number(interval) }
                  : {}),
              },
              ...(target === "session"
                ? { sessionId: session }
                : {
                    projectId: project,
                    runtimeId: runtime,
                    selections: JSON.parse(selections),
                  }),
            };
            await apiClient.post("/scheduled-jobs", body, { token });
            setContent("");
          });
        }}
      >
        <label>
          目标
          <select value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="session">已有会话</option>
            <option value="template">项目＋运行时模板</option>
          </select>
        </label>
        {target === "session" ? (
          <label>
            会话
            <select
              required
              value={session}
              onChange={(e) => setSession(e.target.value)}
            >
              <option value="">请选择</option>
              {sessions
                .filter((s) => !s.archived)
                .map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.title ?? s.id}
                  </option>
                ))}
            </select>
          </label>
        ) : (
          <>
            <label>
              项目
              <select
                required
                value={project}
                onChange={(e) => {
                  setProject(e.target.value);
                  setRuntime("");
                }}
              >
                <option value="">请选择</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <button type="button" onClick={() => setAdding(true)}>＋ 新建项目</button>
            {adding && <ProjectEditorDialog editor={{mode:"create"}} connectors={connectors} projects={projects}
              preferredConnectorId={connectorId} onOpenChange={setAdding} onUpdate={updateProject}
              onCreate={async payload => {
                const p = await createProject(payload)
                if (p) {setProject(p.id);setRuntime("")}
                return p
              }} />}
            <div className="grid grid-cols-3 gap-2">
              {runtimes.filter(r => r.connectorId === connectorId).map(r =>
                <AiChoiceCard key={r.runtimeId} id={r.runtimeId} label={r.name || r.runtimeType} runtime={r.runtimeType}
                  selected={runtime === r.runtimeId} onSelect={() => setRuntime(r.runtimeId)} />)}
            </div>
            <label>
              模型
              <select
                value={JSON.parse(selections).model ?? ""}
                onChange={(e) =>
                  setSelections(JSON.stringify({ model: e.target.value }))
                }
              >
                <option value="">请选择模型和思考强度</option>
                {models.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </select>
            </label>
          </>
        )}
        <label>
          指令
          <textarea
            required
            value={content}
            onChange={(e) => setContent(e.target.value)}
          />
        </label>
        <label>
          计划
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="once">一次性</option>
            <option value="daily">每天</option>
            <option value="weekly">每周</option>
            <option value="interval">自定义间隔</option>
          </select>
        </label>
        <label>
          起始时间（含 UTC 偏移，如 2026-12-04T09:00:00+08:00）
          <input
            required
            value={start}
            onChange={(e) => setStart(e.target.value)}
          />
        </label>
        <label>
          时区
          <input
            required
            value={zone}
            onChange={(e) => setZone(e.target.value)}
          />
        </label>
        {kind === "weekly" && (
          <label>
            星期
            <select
              value={weekday}
              onChange={(e) => setWeekday(e.target.value)}
            >
              {["一", "二", "三", "四", "五", "六", "日"].map((v, i) => (
                <option key={i} value={i}>
                  星期{v}
                </option>
              ))}
            </select>
          </label>
        )}
        {kind === "interval" && (
          <label>
            间隔秒数
            <input
              type="number"
              min="1"
              value={interval}
              onChange={(e) => setIntervalSeconds(e.target.value)}
            />
          </label>
        )}
        <button
          disabled={
            busy || (target === "template" && !runtime) ||
            (target === "template" &&
              models.length > 0 &&
              !JSON.parse(selections).model)
          }
          type="submit"
        >
          创建定时任务
        </button>
      </form>
      <section aria-label="任务列表">
        {jobs.map((job) => (
          <article
            id={"scheduled-job-" + job.id}
            className="border rounded p-3 my-2"
            key={job.id}
          >
            <p>{job.content}</p>
            <p>
              {job.sessionId
                ? (sessions.find((s) => s.id === job.sessionId)?.title ??
                  job.sessionId)
                : (projects.find((p) => p.id === job.projectId)?.name ??
                    job.projectId) +
                  " · " +
                  (runtimes.find((r) => r.runtimeId === job.runtimeId)?.name ??
                    job.runtimeId)}
            </p>
            <p>
              {job.enabled ? "已启用" : "已停用"} · 下次触发{" "}
              {job.nextRunAt
                ? new Intl.DateTimeFormat("zh-CN", {
                    timeZone: job.schedule.timezone,
                    dateStyle: "medium",
                    timeStyle: "short",
                  }).format(new Date(job.nextRunAt))
                : "无"}{" "}
              · {job.schedule.timezone}
            </p>
            <button
              disabled={busy}
              onClick={() =>
                void run(() =>
                  apiClient.patch(
                    "/scheduled-jobs/" + job.id,
                    { enabled: !job.enabled },
                    { token },
                  ),
                )
              }
            >
              {job.enabled ? "停用" : "启用"}
            </button>{" "}
            <button
              disabled={busy}
              onClick={() =>
                void run(() =>
                  apiClient.delete("/scheduled-jobs/" + job.id, { token }),
                )
              }
            >
              删除
            </button>
            {job.occurrences.map((o) => (
              <div key={o.id}>
                <time>{o.scheduledAt}</time> · {labels[o.state] ?? o.state}{" "}
                {o.error}
                {o.sessionId && (
                  <button onClick={() => openSession(o.sessionId!)}>
                    查看会话
                  </button>
                )}
                {o.state === "outcome_unknown" && (
                  <button
                    disabled={busy}
                    onClick={() => {
                      if (
                        window.confirm(
                          "执行结果尚未确认。你确定授权再次派发？可能重复执行。",
                        )
                      )
                        void run(() =>
                          apiClient.post(
                            "/scheduled-jobs/" +
                              job.id +
                              "/occurrences/" +
                              o.id +
                              "/retry",
                            {},
                            { token },
                          ),
                        );
                    }}
                  >
                    手动决定重试
                  </button>
                )}
              </div>
            ))}
          </article>
        ))}
      </section>
      <h2>连接器心跳</h2>
      {health?.connectors?.map((c) => (
        <p
          className={
            c.online
              ? "border p-2"
              : "border-2 border-red-600 bg-red-50 text-red-900 p-2"
          }
          key={c.connectorId}
        >
          {c.name} · {c.online ? "在线" : "离线"} · 最后心跳{" "}
          {c.lastHeartbeatAt ?? "尚无心跳"}
        </p>
      ))}
      <h2>运行时心跳</h2>
      {health?.runtimes.map((r) => (
        <p
          className={
            r.online
              ? "border p-2"
              : "border-2 border-red-600 bg-red-50 text-red-900 p-2"
          }
          key={r.connectorId + r.runtimeId}
        >
          {r.name} · {r.online ? "在线" : "离线"} · 最后心跳{" "}
          {r.lastHeartbeatAt ?? "尚无心跳"}
        </p>
      ))}
      {health?.sessions
        .filter((s) => s.suspectedStuck)
        .map((s) => (
          <button
            className="border-2 border-amber-600 p-2"
            key={s.sessionId}
            onClick={() => openSession(s.sessionId)}
          >
            {sessions.find((row) => row.id === s.sessionId)?.title ??
              s.sessionId}{" "}
            · 疑似卡住
          </button>
        ))}
    </section>
  );
}

export function useSessionStuck(token: string, sessionId: string) {
  const [stuck, setStuck] = React.useState(false);
  React.useEffect(() => {
    let active = true;
    setStuck(false);
    if (!token || !sessionId) return () => {
      active = false;
    };
    const read = () =>
      void apiClient
        .get<Health>("/runtime-health", { token })
        .then((r) => {
          if (active)
            setStuck(
              r.sessions.some(
                (s) => s.sessionId === sessionId && s.suspectedStuck,
              ),
            );
        })
        .catch(() => {});
    read();
    const timer = window.setInterval(read, 15000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [token, sessionId]);
  return stuck;
}

export function SessionStuckNotice({
  token,
  sessionId,
}: {
  token: string;
  sessionId: string;
}) {
  const stuck = useSessionStuck(token, sessionId);
  return stuck ? (
    <p role="status" className="border-2 border-amber-600 p-2">
      疑似卡住 · 本轮长时间没有事件
    </p>
  ) : null;
}

export function ScheduledJobsEntry({ token }: { token: string }) {
  const [open, setOpen] = React.useState(false);
  React.useEffect(() => {
    if (new URLSearchParams(window.location.search).has("scheduledJob"))
      setOpen(true);
  }, []);
  return (
    <>
      <button onClick={() => setOpen(true)}>定时任务</button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="flex h-[90vh] max-w-5xl flex-col overflow-hidden">
          <DialogHeader>
            <DialogTitle>定时任务与运行时</DialogTitle>
          </DialogHeader>
          <ScheduledJobs token={token} close={() => setOpen(false)} />
        </DialogContent>
      </Dialog>
    </>
  );
}
