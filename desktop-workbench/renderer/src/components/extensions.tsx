"use client";
import * as React from "react";
import { apiClient } from "@/lib/api";
import { useWorkspace } from "@/components/workspace-context";
type Server = {
  key: string;
  id: string;
  connectorId: string;
  runtimeId: string | null;
  envKeys: string[];
  headerKeys: string[];
  commandConfigured: boolean;
  urlConfigured: boolean;
};
type Request = {
  id: string;
  sessionId: string;
  content: string;
  status: string;
};
type Reviewer = { runtime: string; runtimeId: string; label: string };
export function ExtensionsPanel({
  token,
  close,
}: {
  token: string;
  close: () => void;
}) {
  const { connectors, runtimes, openSession } = useWorkspace();
  const [servers, setServers] = React.useState<Server[]>([]),
    [requests, setRequests] = React.useState<Request[]>([]),
    [connector, setConnector] = React.useState(""),
    [runtime, setRuntime] = React.useState(""),
    [id, setId] = React.useState(""),
    [command, setCommand] = React.useState('["npx","-y","my-mcp-server"]'),
    [url, setUrl] = React.useState(""),
    [env, setEnv] = React.useState("{}"),
    [headers, setHeaders] = React.useState("{}"),
    [kind, setKind] = React.useState("stdio"),
    [credential, setCredential] = React.useState(""),
    [error, setError] = React.useState(""),
    [busy, setBusy] = React.useState(false);
  const [approval, setApproval] = React.useState<Request>(),
    [reviewers, setReviewers] = React.useState<Reviewer[]>([]),
    [reviewer, setReviewer] = React.useState(""),
    [tests, setTests] = React.useState("");
  const generation = React.useRef(0);
  const refresh = React.useCallback(async () => {
    const turn = generation.current;
    const [mcp, inbox] = await Promise.all([
      apiClient.get<{ servers: Server[] }>("/extensions/mcp", { token }),
      apiClient.get<{ requests: Request[] }>("/extensions/review-requests", {
        token,
      }),
    ]);
    if (turn === generation.current) {
      setServers(mcp.servers);
      setRequests(inbox.requests);
    }
  }, [token]);
  React.useEffect(() => {
    generation.current++;
    let active = true;
    setServers([]);
    setRequests([]);
    setCredential("");
    const read = () => {
      if (active)
        void refresh().catch((e) => {
          if (active) setError(String(e));
        });
    };
    read();
    const timer = window.setInterval(read, 5000);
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
      <h1 className="text-xl">MCP 与扩展</h1>
      {error && <p role="alert">{error}</p>}
      <p>
        自定义 CLI 通过 Connector 的 AA_CUSTOM_RUNTIMES_FILE 配置注册，重启
        Connector 后出现在运行时列表。MCP 变更在运行时下次启动生效。
      </p>
      <form
        className="grid max-w-xl gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void run(async () => {
            await apiClient.post(
              "/extensions/mcp",
              {
                id,
                connectorId: connector,
                runtimeId: runtime || null,
                ...(kind === "stdio"
                  ? { command: JSON.parse(command) }
                  : { url }),
                env: JSON.parse(env),
                headers: JSON.parse(headers),
              },
              { token },
            );
            setEnv("{}");
            setHeaders("{}");
          });
        }}
      >
        <label>
          设备
          <select
            required
            value={connector}
            onChange={(e) => {
              setConnector(e.target.value);
              setRuntime("");
            }}
          >
            <option value="">请选择</option>
            {connectors.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          作用域
          <select value={runtime} onChange={(e) => setRuntime(e.target.value)}>
            <option value="">此设备全局（支持 MCP 管理的运行时）</option>
            {runtimes
              .filter(
                (r) =>
                  r.connectorId === connector &&
                  r.capabilities?.mcpManagement,
              )
              .map((r) => (
                <option key={r.runtimeId} value={r.runtimeId}>
                  {r.name}
                </option>
              ))}
          </select>
        </label>
        <label>
          服务名
          <input required value={id} onChange={(e) => setId(e.target.value)} />
        </label>
        <label>
          传输
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="stdio">命令行</option>
            <option value="http">HTTPS</option>
          </select>
        </label>
        {kind === "stdio" ? (
          <label>
            启动命令 argv JSON
            <input
              required
              value={command}
              onChange={(e) => setCommand(e.target.value)}
            />
          </label>
        ) : (
          <label>
            HTTPS URL
            <input
              required
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
            />
          </label>
        )}
        <label>
          环境变量 JSON
          <input
            type="password"
            value={env}
            onChange={(e) => setEnv(e.target.value)}
          />
        </label>
        <label>
          请求头 JSON
          <input
            type="password"
            value={headers}
            onChange={(e) => setHeaders(e.target.value)}
          />
        </label>
        <button disabled={busy}>添加服务</button>
      </form>
      {servers.map((s) => (
        <article className="border p-2" key={s.key}>
          <p>
            {s.id} · {s.runtimeId ?? "全局"} ·{" "}
            {s.commandConfigured ? "命令行" : "HTTPS"}
          </p>
          <p>
            环境变量键 {s.envKeys.join("、")}；请求头键{" "}
            {s.headerKeys.join("、")}
          </p>
          <button
            disabled={busy}
            onClick={() =>
              void run(() =>
                apiClient.delete("/extensions/mcp/" + s.key, { token }),
              )
            }
          >
            移除服务
          </button>
        </article>
      ))}
      <h2>外部 Agent 凭据</h2>
      <p>MCP 地址 /api/v2/mcp；凭据仅可提交待用户处理的审核请求。</p>
      <button
        disabled={busy}
        onClick={() =>
          void run(async () => {
            const r = await apiClient.post<{ token: string }>(
              "/extensions/credentials",
              {},
              { token },
            );
            setCredential(r.token);
          })
        }
      >
        生成专用凭据
      </button>{" "}
      <button
        disabled={busy}
        onClick={() =>
          void run(async () => {
            await apiClient.delete("/extensions/credentials", { token });
            setCredential("");
          })
        }
      >
        撤销全部专用凭据
      </button>
      {credential && (
        <div>
          <p>仅显示一次，请妥善保管</p>
          <input type="password" readOnly value={credential} />
          <button
            onClick={() => void navigator.clipboard.writeText(credential)}
          >
            复制凭据
          </button>
          <button onClick={() => setCredential("")}>关闭显示</button>
        </div>
      )}
      <h2>待处理审核请求</h2>
      {requests.map((r) => (
        <article className="border p-3" key={r.id}>
          <p>{r.content}</p>
          <p>{r.status === "pending" ? "待用户批准" : "已批准"}</p>
          <button onClick={() => openSession(r.sessionId)}>查看来源会话</button>
          {r.status === "pending" && (
            <button
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  const candidates = await apiClient.get<{
                    reviewers: Reviewer[];
                  }>("/sessions/" + r.sessionId + "/review-loop", { token });
                  setApproval(r);
                  setReviewers(candidates.reviewers);
                  setReviewer("");
                })
              }
            >
              选择审核方
            </button>
          )}
        </article>
      ))}
      {approval && (
        <form
          className="grid max-w-xl gap-2 border p-3"
          onSubmit={(e) => {
            e.preventDefault();
            const target = reviewers.find((r) => r.runtimeId === reviewer);
            if (target)
              void run(async () => {
                await apiClient.post(
                  "/extensions/review-requests/" + approval.id + "/approve",
                  {
                    reviewer: {
                      runtime: target.runtime,
                      runtimeId: target.runtimeId,
                      selections: {},
                    },
                    tests: [{ command: tests, timeoutSeconds: 120 }],
                  },
                  { token },
                );
                setApproval(undefined);
              });
          }}
        >
          <label>
            审核方
            <select
              required
              value={reviewer}
              onChange={(e) => setReviewer(e.target.value)}
            >
              <option value="">请选择</option>
              {reviewers.map((r) => (
                <option key={r.runtimeId} value={r.runtimeId}>
                  {r.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            测试命令
            <input
              required
              value={tests}
              onChange={(e) => setTests(e.target.value)}
            />
          </label>
          <button disabled={busy}>批准并按授权路径开审</button>
          <button type="button" onClick={() => setApproval(undefined)}>
            取消
          </button>
        </form>
      )}
    </section>
  );
}
