"use client";
import * as React from "react";
import { apiClient } from "@/lib/api";
import { useWorkspace } from "@/components/workspace-context";
type Member = {
  runtimeId: string;
  runtime: string;
  name: string;
  available: boolean;
  reason?: string;
  activity?: string;
};
type Committee = {
  id: string;
  topic: string;
  members: Member[];
  status: string;
  round: number;
  group: number;
  maxRounds: number;
  messages: {
    sender: string;
    mentions: string[];
    content: string;
    round: number;
    group: number;
  }[];
  summary?: { text: string } | null;
  usageLinks: {
    runtimeId: string;
    state: string;
    usage: Record<string, unknown> | null;
    cost: null;
  }[];
};
export function CommitteePanel({
  token,
  close,
}: {
  token: string;
  close: () => void;
}) {
  const { connectors } = useWorkspace();
  const [connector, setConnector] = React.useState(""),
    [members, setMembers] = React.useState<Member[]>([]),
    [chosen, setChosen] = React.useState<Record<string, string>>({});
  const [chosenConnectors, setChosenConnectors] = React.useState<
    Record<string, string>
  >({});
  const [topic, setTopic] = React.useState(""),
    [rounds, setRounds] = React.useState(2),
    [rows, setRows] = React.useState<Committee[]>([]),
    [drafts, setDrafts] = React.useState<Record<string, string>>({}),
    [error, setError] = React.useState(""),
    [busy, setBusy] = React.useState(false);
  React.useEffect(() => {
    let active = true;
    setMembers([]);
    if (connector)
      void apiClient
        .get<{ members: Member[] }>(
          "/committees/members/" + encodeURIComponent(connector),
          { token },
        )
        .then((r) => {
          if (active) setMembers(r.members);
        })
        .catch((e) => {
          if (active) setError(String(e));
        });
    return () => {
      active = false;
    };
  }, [connector, token]);
  const generation = React.useRef(0);
  const refresh = React.useCallback(async () => {
    const turn = generation.current;
    const r = await apiClient.get<{ committees: Committee[] }>("/committees", {
      token,
    });
    if (turn === generation.current) setRows(r.committees);
  }, [token]);
  React.useEffect(() => {
    generation.current++;
    let active = true;
    setRows([]);
    const read = () => {
      if (active)
        void refresh().catch((e) => {
          if (active) setError(String(e));
        });
    };
    read();
    const timer = window.setInterval(read, 3000);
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
      <h1 className="text-xl">临时委员会</h1>
      <p>仅原生 OAuth 成员暂不可参加；请先配置可用的无工具模型连接。</p>
      <p>成员只讨论委员会记录。发言轮次有上限，结束后由你决定后续行动。</p>
      {error && <p role="alert">{error}</p>}
      <form
        className="grid max-w-xl gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void run(() =>
            apiClient.post(
              "/committees",
              {
                connectorId: connector,
                topic,
                maxRounds: rounds,
                members: Object.entries(chosen).map(
                  ([runtimeId, activity]) => ({
                    runtimeId,
                    activity,
                    connectorId: chosenConnectors[runtimeId] ?? connector,
                  }),
                ),
              },
              { token },
            ),
          );
        }}
      >
        <label>
          设备
          <select
            required
            value={connector}
            onChange={(e) => setConnector(e.target.value)}
          >
            <option value="">请选择</option>
            {connectors.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        {members.map((m) => (
          <div key={m.runtimeId}>
            <label>
              <input
                type="checkbox"
                disabled={!m.available}
                checked={m.runtimeId in chosen}
                onChange={(e) => {
                  if (e.target.checked)
                    setChosenConnectors((old) => ({
                      ...old,
                      [m.runtimeId]: connector,
                    }));
                  const checked = e.target.checked;
                  setChosen((old) => {
                    const next = { ...old };
                    if (checked) next[m.runtimeId] = "mentioned";
                    else delete next[m.runtimeId];
                    return next;
                  });
                }}
              />
              {m.name}
            </label>
            {m.runtimeId in chosen && (
              <select
                aria-label={m.name + "活跃度"}
                value={chosen[m.runtimeId]}
                onChange={(e) =>
                  setChosen({ ...chosen, [m.runtimeId]: e.target.value })
                }
              >
                <option value="silent">静默</option>
                <option value="mentioned">被@才发言</option>
                <option value="active">积极参与</option>
              </select>
            )}
            {!m.available && <p>{m.reason}</p>}
          </div>
        ))}
        <p>已选成员 · {Object.keys(chosen).join("、") || "无"}</p>
        <label>
          议题
          <textarea
            required
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
          />
        </label>
        <label>
          本组轮数
          <input
            type="number"
            min={1}
            max={5}
            value={rounds}
            onChange={(e) => setRounds(Number(e.target.value))}
          />
        </label>
        <button
          disabled={
            busy ||
            Object.keys(chosen).length < 2 ||
            Object.keys(chosen).length > 3
          }
        >
          建立委员会并提交议题
        </button>
      </form>
      {rows.map((row) => (
        <article className="border rounded p-3 space-y-2" key={row.id}>
          <h2>{row.topic}</h2>
          <p>
            第 {row.group} 组 · 第 {row.round}/{row.maxRounds} 轮 ·{" "}
            {row.status === "running"
              ? "议事中"
              : row.status === "finished"
                ? "已结束"
                : row.status === "decision_required" ? "熔断待拍板" : "执行结果待核查"}
          </p>
          <p>
            {row.members
              .map((m) => m.name + "（@" + m.runtimeId + "）")
              .join("、")}{" "}
            · @all 通知全体
          </p>
          {row.messages.map((m, i) => (
            <div className="border-t p-2" key={i}>
              <p>
                {m.sender === "user"
                  ? "你"
                  : (row.members.find((r) => r.runtimeId === m.sender)?.name ??
                    m.sender)}{" "}
                → {m.mentions.join("、") || "无指定成员"} · {m.group}/{m.round}
              </p>
              <p className="whitespace-pre-wrap">{m.content}</p>
            </div>
          ))}
          {row.summary && (
            <pre className="whitespace-pre-wrap border p-3">
              {row.summary.text}
            </pre>
          )}
          <details>
            <summary>委员会调用记账</summary>
            <p>committeeId · {row.id}；价格统计待成本组件集成。</p>
            {row.usageLinks.map((u, i) => (
              <p key={i}>
                {u.runtimeId} · {u.state} ·{" "}
                {u.usage ? JSON.stringify(u.usage) : "用量待核查"}
              </p>
            ))}
          </details>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void run(async () => {
                await apiClient.post(
                  "/committees/" + row.id + "/messages",
                  { operationId: crypto.randomUUID(), content: drafts[row.id] },
                  { token },
                );
                setDrafts({ ...drafts, [row.id]: "" });
              });
            }}
          >
            <textarea
              aria-label="用户发言"
              required
              value={drafts[row.id] ?? ""}
              onChange={(e) =>
                setDrafts({ ...drafts, [row.id]: e.target.value })
              }
            />
            <button disabled={busy || row.status === "running"}>
              发言并授权新轮次组
            </button>
          </form>
        </article>
      ))}
    </section>
  );
}
