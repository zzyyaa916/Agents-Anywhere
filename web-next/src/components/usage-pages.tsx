"use client";
import * as React from "react";
import { apiClient } from "@/lib/api";
import { useAuth } from "@/components/auth/auth-context";
export type CostRow = {
  key: string;
  label?: string;
  tokens: number;
  cost: string | null;
  unpricedTokens: number;
};
export type CostReport = {
  currency: string;
  priceCurrency?: string | null;
  exchangeRate?: string | null;
  exchangeRateSource?: string | null;
  totals: Omit<CostRow, "key"> & { units: number };
  byDay: CostRow[];
  byAI: CostRow[];
  byProject: CostRow[];
  categories: CostRow[];
};
export function costCsv(data: CostReport) {
  const quote = (v: unknown) =>
    '"' + String(v ?? "").replaceAll('"', '""') + '"';
  return [
    ["dimension", "key", "tokens", "estimated_cost", "currency", "unpriced_tokens"],
    ...(["byDay", "byAI", "byProject", "categories"] as const).flatMap((k) =>
      data[k].map((r) => [
        k,
        /^[=+\-@]/.test(r.key) ? "'" + r.key : r.key,
        r.tokens,
        r.cost,
        data.currency,
        r.unpricedTokens,
      ]),
    ),
  ]
    .map((r) => r.map(quote).join(","))
    .join("\r\n");
}
export function CostSummary({
  data,
  loading = false,
}: {
  data: CostReport | null;
  loading?: boolean;
}) {
  if (loading) return <p role="status">加载中…</p>;
  if (!data?.totals) return <p role="status">统计暂不可用</p>;
  if (!data.totals.units) return <p>暂无消耗记录</p>;
  return (
    <div className="space-y-2">
      <p>Token 消耗：{data.totals.tokens}</p>
      <p>
        按价目表估算：{data.totals.cost ?? "价格未配置"}{" "}
        {data.totals.cost !== null ? data.currency : ""}
      </p>
      {data.totals.unpricedTokens > 0 && (
        <p>未定价 Token：{data.totals.unpricedTokens}</p>
      )}
      {(
        [
          ["byAI", "按 AI"],
          ["byProject", "按项目"],
          ["categories", "审核开销"],
        ] as const
      ).map(([key, label]) => (
        <div key={key}>
          <strong>{label}</strong>
          {data[key].map((row) => (
            <p key={row.key}>
              {row.key === "review"
                ? "审核闭环"
                : row.key === "ordinary"
                  ? "普通消耗"
                  : (row.label ?? row.key)}
              ：{row.tokens} · {row.cost ?? "价格未配置"}
            </p>
          ))}
        </div>
      ))}
    </div>
  );
}
export function UsagePages({ children }: { children: React.ReactNode }) {
  const { session } = useAuth();
  const token = session?.accessToken;
  const [range, setRange] = React.useState("7d"),
    [saved, setSaved] = React.useState<{
      key: string;
      data: CostReport;
    } | null>(null),
    [balance, setBalance] = React.useState<{
      key: string;
      rows: {
        connectorId: string;
        runtimeId: string;
        status: string;
        balances: { currency: string; total: string }[];
      }[];
    } | null>(null),
    [page, setPage] = React.useState(0);
  const [failed, setFailed] = React.useState<string | null>(null);
  const viewport = React.useRef<HTMLDivElement>(null),
    drag = React.useRef<number | null>(null);
  const key = JSON.stringify([token, range]);
  const data = saved?.key === key ? saved.data : null;
  React.useEffect(() => {
    let alive = true;
    const read = () => {
      if (!token) return;
      void apiClient
        .get<CostReport>(`/cost-stats?range=${range}`, { token })
        .then((data) => {
          if (alive) {
            setSaved({ key, data });
            setFailed(null);
          }
        })
        .catch(() => {
          if (alive) {
            setSaved(null);
            setFailed(key);
          }
        });
      void apiClient
        .get<{ balances: NonNullable<typeof balance>["rows"] }>(
          "/dsh-balances",
          { token },
        )
        .then((data) => {
          if (alive)
            setBalance({
              key: token,
              rows: Array.isArray(data.balances) ? data.balances : [],
            });
        })
        .catch(() => {
          if (alive) setBalance(null);
        });
    };
    read();
    const timer = setInterval(read, 60000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [token, range, key]);
  function go(next: number) {
    setPage(next);
    viewport.current?.scrollTo?.({
      left: next * viewport.current.clientWidth,
      behavior: "smooth",
    });
  }
  function download() {
    if (!data?.totals) return;
    const url = URL.createObjectURL(
      new Blob(["\ufeff" + costCsv(data)], { type: "text/csv;charset=utf-8" }),
    );
    const a = document.createElement("a");
    a.href = url;
    a.download = "aa-estimated-costs.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 0);
  }
  return (
    <div>
      <div
        ref={viewport}
        className="flex w-full snap-x snap-mandatory overflow-x-auto"
        onScroll={(e) => {
          if (e.currentTarget.clientWidth)
            setPage(
              Math.round(
                e.currentTarget.scrollLeft / e.currentTarget.clientWidth,
              ),
            );
        }}
        onPointerDown={(e) => {
          if (e.pointerType === "mouse") drag.current = e.clientX;
        }}
        onPointerUp={(e) => {
          if (drag.current !== null && Math.abs(e.clientX - drag.current) > 40)
            go(e.clientX < drag.current ? 1 : 0);
          drag.current = null;
        }}
      >
        <section className="w-full shrink-0 snap-start" aria-label="剩余额度">
          {children}
          <div className="mt-2">
            <strong>DeepSeek Harness 余额</strong>
            {balance && balance.key === token && balance.rows.length ? (
              balance.rows.map((row) => (
                <p key={row.connectorId + row.runtimeId}>
                  {row.runtimeId} ·{" "}
                  {row.status === "unknown"
                    ? "未知"
                    : row.status === "insufficient"
                      ? "余额不足 · " +
                        row.balances
                          .map((b) => `${b.total} ${b.currency}`)
                          .join(" / ")
                      : row.balances
                          .map((b) => `${b.total} ${b.currency}`)
                          .join(" / ")}
                </p>
              ))
            ) : (
              <p>未知 · 暂无可读取账户</p>
            )}
          </div>
        </section>
        <section className="w-full shrink-0 snap-start" aria-label="消耗统计">
          <select
            aria-label="统计时间范围"
            value={range}
            onChange={(e) => setRange(e.target.value)}
          >
            <option value="today">今天</option>
            <option value="7d">近 7 天</option>
            <option value="month">本月</option>
          </select>
          <p>按价目表估算，非官方账单</p>
          <CostSummary data={data} loading={!data && failed !== key} />
          <button disabled={!data} onClick={download}>
            导出 CSV
          </button>
        </section>
      </div>
      <nav aria-label="用量页码" className="mt-2 flex justify-center gap-4">
        <button
          aria-current={page === 0 ? "page" : undefined}
          onClick={() => go(0)}
        >
          ● 1
        </button>
        <button
          aria-current={page === 1 ? "page" : undefined}
          onClick={() => go(1)}
        >
          ● 2
        </button>
      </nav>
    </div>
  );
}
