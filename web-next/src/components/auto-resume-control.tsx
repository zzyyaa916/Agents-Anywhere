"use client";
import * as React from "react";
import { autoResumeApi, type ResumeView } from "@/features/auto-resume/api";
export function AutoResumeControl({
  token,
  sessionId,
}: {
  token: string;
  sessionId: string;
}) {
  const key = JSON.stringify([token, sessionId]),
    active = React.useRef(key);
  active.current = key;
  const [saved, setSaved] = React.useState<{
      key: string;
      view: ResumeView;
    } | null>(null),
    [busy, setBusy] = React.useState(false),
    [error, setError] = React.useState("");
  const data = saved?.key === key ? saved.view : null;
  React.useEffect(() => {
    let current = true;
    setBusy(false);
    setError("");
    const read = () =>
      void autoResumeApi
        .get(token, sessionId)
        .then((view) => {
          if (current) setSaved({ key, view });
        })
        .catch(() => {
          if (current) setError("自动续跑状态读取失败");
        });
    read();
    const timer = setInterval(read, 15000);
    return () => {
      current = false;
      clearInterval(timer);
    };
  }, [token, sessionId, key]);
  return (
    <div className="border-b px-4 py-1 text-xs" aria-label="限额自动续跑">
      <label>
        <input
          type="checkbox"
          checked={!!data?.available && data.enabled}
          disabled={busy || !data?.available}
          onChange={async (e) => {
            const enabled = e.target.checked;
            setBusy(true);
            try {
              const view = await autoResumeApi.set(token, sessionId, enabled);
              if (active.current === key) {
                setSaved({ key, view });
                setError("");
              }
            } catch {
              if (active.current === key) setError("自动续跑设置保存失败");
            } finally {
              if (active.current === key) setBusy(false);
            }
          }}
        />
        限额恢复后自动续跑
      </label>
      <span>
        {" "}
        ·{" "}
        {!data
          ? error || "正在检查可用性"
          : data.available
            ? data.enabled
              ? "已开启，恢复后仍须服务端确认"
              : "已关闭"
            : data.reason}
      </span>
      {data?.pending && (
        <span>
          {" "}
          · {data.pending.state} · 连续续跑 {data.pending.attempt}/3
        </span>
      )}
      {data && error && <span role="status">{error}</span>}
    </div>
  );
}
