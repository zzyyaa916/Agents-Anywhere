"use client";
import * as React from "react";
import { autoResumeApi, type ResumeView } from "@/features/auto-resume/api";
type ControlProps = {
  token: string;
  sessionId: string;
  runtime?: string;
  runtimeStatus?: string;
};

export function AutoResumeControl(props: ControlProps) {
  return useAutoResumeControl(props).control;
}

export function useAutoResumeControl({ token, sessionId, runtime, runtimeStatus }: ControlProps) {
  const key = JSON.stringify([token, sessionId]),
    active = React.useRef(key);
  active.current = key;
  const revision = React.useRef(0);
  const saving = React.useRef<string | null>(null);
  const [saved, setSaved] = React.useState<{
      key: string;
      view: ResumeView;
    } | null>(null),
    [busy, setBusy] = React.useState(false),
    [error, setError] = React.useState("");
  const data = saved?.key === key ? saved.view : null;
  React.useEffect(() => {
    if (!token || !sessionId) return;
    let current = true;
    setBusy(saving.current === key);
    setError("");
    const read = () => {
      if (saving.current === key) return;
      const request = ++revision.current;
      void autoResumeApi.get(token, sessionId).then((view) => {
        if (current && revision.current === request) { setSaved({ key, view }); setError(""); }
      }).catch(() => {
        if (current && revision.current === request) setError("自动续跑状态读取失败");
      });
    };
    read();
    const timer = setInterval(read, 15000);
    return () => {
      current = false;
      clearInterval(timer);
    };
  }, [token, sessionId, key, runtimeStatus]);
  const enabled = !!data?.available && data.enabled;
  const stateText = !data
    ? error || "正在检查可用性"
    : data.available
      ? data.enabled
        ? "已开启，恢复后仍须服务端确认"
        : "已关闭"
      : data.reason ?? "";
  const hint = runtime === "codex"
    ? "额度耗尽后暂停。原账号恢复或你在同一设备切换到有额度的 Codex 账号后，核实通过会在原会话继续。"
    : runtime === "claude"
      ? "Claude Code 会在原账号额度恢复并通过核实后继续本会话。"
      : runtime === "dsh"
        ? "DeepSeek Harness 会在原账号余额恢复并通过核实后继续本会话。"
        : "额度或余额恢复并通过核实后继续原会话。";
  const states: Record<string, string> = {
    waiting: data?.pending?.type === "balance" ? "余额不足" : "等待额度恢复", claimed: "正在核实", sending: "正在投递", sent: "续跑消息已投递",
    unknown: "投递结果待核查", expired: "等待已过期", capped: "已达续跑上限",
    cancelled: "已取消", unsupported: "暂不支持",
  };
  const pendingText = data?.pending
    ? ` · ${states[data.pending.state] ?? "待核实"} · 连续续跑 ${data.pending.attempt}/3`
    : "";
  const control = (
    <div
      className="flex items-center text-xs text-muted-foreground"
      data-slot="session-auto-resume"
      title={`${hint} · ${stateText}${pendingText}`}
    >
      <label className="inline-flex cursor-pointer items-center gap-1.5 whitespace-nowrap">
        <span>自动续跑</span>
        <span className="relative inline-flex h-[18px] w-8 items-center">
          <input
            type="checkbox"
            role="switch"
            aria-label="自动续跑"
            checked={enabled}
            disabled={busy || !data?.available}
            onChange={async (e) => {
              if (saving.current === key) return;
              saving.current = key;
              ++revision.current;
              const next = e.target.checked;
              setBusy(true);
              try {
                const view = await autoResumeApi.set(token, sessionId, next);
                if (active.current === key) {
                  setSaved({ key, view });
                  setError("");
                }
              } catch {
                if (active.current === key) setError("自动续跑设置保存失败");
              } finally {
                if (saving.current === key) saving.current = null;
                if (active.current === key) setBusy(false);
              }
            }}
            className="peer sr-only"
          />
          <span
            aria-hidden="true"
            className="absolute inset-0 rounded-full bg-[#d8d8d2] transition-colors peer-checked:bg-[#1f9d55] peer-disabled:opacity-40 peer-focus-visible:ring-2 peer-focus-visible:ring-ring peer-focus-visible:ring-offset-2"
          />
          <span
            aria-hidden="true"
            className="absolute left-[3px] top-[3px] size-3 rounded-full bg-white shadow-[0_1px_2px_rgba(0,0,0,0.2)] transition-[left] peer-checked:left-[17px]"
          />
        </span>
      </label>
      <span className="sr-only" role="status">
        {hint}
        {stateText}
        {pendingText}
      </span>
      {data && error && (
        <span className="ml-2 text-destructive" role="alert">
          {error}
        </span>
      )}
    </div>
  );
  return { control, view: error ? null : data };
}
