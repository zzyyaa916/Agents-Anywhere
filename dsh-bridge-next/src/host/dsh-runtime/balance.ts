import { createHash } from "node:crypto";
import { createRequire } from "node:module";
const unknown = { status: "unknown", accountKey: null, balances: [] };
type Wallet = { currency: unknown; balance: unknown };
/** Exact decimal sum for the official recharge/bonus wallets, including exponent notation. */
export function walletTotals(wallets: Wallet[]) {
  const groups = new Map<string, { n: bigint; scale: number }[]>();
  for (const row of wallets) {
    if (
      !["USD", "CNY"].includes(String(row.currency)) ||
      typeof row.balance !== "string" ||
      row.balance.length > 128
    )
      throw Error("invalid wallet");
    const match = /^(-?)(\d*)(?:\.(\d*))?(?:e([+-]?\d+))?$/i.exec(row.balance);
    if (!match || !(match[2] || match[3])) throw Error("invalid decimal");
    const exponent = Number(match[4] ?? 0);
    if (!Number.isInteger(exponent) || Math.abs(exponent) > 100)
      throw Error("invalid exponent");
    let n = BigInt((match[1] || "") + (match[2] || "0") + (match[3] || "")),
      scale = (match[3]?.length ?? 0) - exponent;
    if (scale < 0) {
      n *= 10n ** BigInt(-scale);
      scale = 0;
    }
    const currency = String(row.currency);
    const values = groups.get(currency) ?? [];
    values.push({ n, scale });
    groups.set(currency, values);
  }
  return [...groups].map(([currency, values]) => {
    const scale = Math.max(...values.map((v) => v.scale)),
      sum = values.reduce(
        (n, v) => n + v.n * 10n ** BigInt(scale - v.scale),
        0n,
      );
    const digits = (sum < 0n ? -sum : sum).toString().padStart(scale + 1, "0");
    return {
      currency,
      total:
        (sum < 0n ? "-" : "") +
        (scale ? digits.slice(0, -scale) + "." + digits.slice(-scale) : digits),
    };
  });
}
async function read(
  ctx: { get(name: string): unknown },
  request: typeof fetch,
  provider?: string,
) {
  let stage = "harness_unavailable";
  try {
    const account = ctx.get("deepseekAccount") as
      | {
          getState(): Promise<{ status: string }>;
          getProfile(
            client: unknown,
          ): Promise<{ status: string; value: { id: string | null } } | null>;
          getBalance(
            client: unknown,
          ): Promise<{
            status: string;
            value: Wallet[];
            bonusWallets: Wallet[];
          } | null>;
        }
      | undefined;
    if (account && provider !== "deepseek-official") {
      const state = await account.getState();
      if (state.status === "credential-stored") {
        let version = "unknown";
        try {
          version = String(
            createRequire(import.meta.url)(
              "@deepseek-ai/dsh-typert-protocol/package.json",
            ).version,
          );
        } catch {}
        const client = {
          version,
          locale: "zh_CN",
          timezoneOffsetSeconds: -new Date().getTimezoneOffset() * 60,
        };
        const [profile, balance] = await Promise.all([
          account.getProfile(client),
          account.getBalance(client),
        ]);
        if (
          profile?.status !== "ready" ||
          !profile.value?.id ||
          balance?.status !== "ready" ||
          !Array.isArray(balance.value) ||
          !Array.isArray(balance.bonusWallets)
        )
          return unknown;
        const balances = walletTotals([
          ...balance.value,
          ...balance.bonusWallets,
        ]);
        if (!balances.length) return unknown;
        const available =
          balances.every((b) => !b.total.startsWith("-")) &&
          balances.some((b) => /[1-9]/.test(b.total));
        return {
          status: available ? "available" : "insufficient",
          accountKey: createHash("sha256")
            .update("deepseek-account\0" + profile.value.id)
            .digest("hex"),
          balances,
        };
      }
      if (state.status !== "signed-out" || provider === "deepseek-account")
        return unknown;
    }
    if (provider === "deepseek-account") return unknown;
    const auth = ctx.get("deepseekAuth") as
      | {
          authorize(
            request: unknown,
            signal?: AbortSignal,
          ): Promise<
            { kind: string; headers: Record<string, string> } | undefined
          >;
        }
      | undefined;
    let key: string | undefined;
    if (auth) {
      const grant = await auth.authorize(
        {
          consumer: "agents-anywhere-balance",
          accepts: ["api-key"],
          billing: "api-key",
          route: "deepseek-official",
          destination: { url: "https://api.deepseek.com/user/balance" },
        },
        AbortSignal.timeout(8000),
      );
      const header = grant && new Headers(grant.headers).get("authorization");
      if (grant?.kind !== "api-key" || !header?.startsWith("Bearer "))
        return unknown;
      key = header.slice(7);
    } else {
      // Old hosts can show the default key, but cannot prove a session's configured route.
      if (provider === "deepseek-official") return unknown;
      const service = ctx.get("credentials") as
        | { resolve(ref: string): Promise<{ value: string } | undefined> }
        | undefined;
      key = service
        ? (await service.resolve("DEEPSEEK_API_KEY"))?.value
        : process.env.DEEPSEEK_API_KEY;
    }
    if (!key) {
      console.warn("[AA balance] credential_unavailable");
      return unknown;
    }
    stage = "network_failed";
    const response = await request("https://api.deepseek.com/user/balance", {
      headers: { Authorization: `Bearer ${key}` },
      redirect: "error",
      signal: AbortSignal.timeout(8000),
    });
    if (!response.ok) {
      console.warn("[AA balance]", [401, 403].includes(response.status) ? "auth_rejected" : "upstream_http_error");
      return unknown;
    }
    stage = "invalid_response";
    const data = (await response.json()) as {
      is_available?: unknown;
      balance_infos?: { currency: unknown; total_balance: unknown }[];
    };
    if (
      typeof data.is_available !== "boolean" ||
      !Array.isArray(data.balance_infos) ||
      !data.balance_infos.length
    ) {
      console.warn("[AA balance] invalid_response");
      return unknown;
    }
    const balances = walletTotals(
      data.balance_infos.map((b) => ({
        currency: b.currency,
        balance: b.total_balance,
      })),
    );
    if (!balances.length) return unknown;
    const available = data.is_available && balances.some(b => /[1-9]/.test(b.total)) && balances.every(b => !b.total.startsWith("-"));
    return {
      status: available ? "available" : "insufficient",
      accountKey: createHash("sha256")
        .update("deepseek\0" + key)
        .digest("hex"),
      balances,
    };
  } catch {
    console.warn("[AA balance]", stage);
    return unknown;
  }
}
/** A failed account read never falls back to a different credential/account. */
export async function readBalance(
  ctx: { get(name: string): unknown },
  request: typeof fetch = fetch,
  provider?: string,
) {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      read(ctx, request, provider),
      new Promise<typeof unknown>((resolve) => {
        timer = setTimeout(() => resolve(unknown), 8000);
        timer.unref?.();
      }),
    ]);
  } finally {
    if (timer) clearTimeout(timer);
  }
}
