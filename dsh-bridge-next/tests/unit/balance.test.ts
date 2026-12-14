import test from "node:test";
import assert from "node:assert/strict";
import { readBalance } from "../../src/host/dsh-runtime/balance.js";
for (const available of [true, false])
  test(`official balance ${available}`, async () => {
    let header = "";
    const secret = "fixture-not-a-real-key";
    const result = await readBalance(
      {
        get: (name) =>
          name === "credentials"
            ? { resolve: async () => ({ value: secret }) }
            : undefined,
      },
      (async (url, init) => {
        assert.equal(url, "https://api.deepseek.com/user/balance");
        header = (init!.headers as Record<string, string>).Authorization;
        return new Response(
          JSON.stringify({
            is_available: available,
            balance_infos: [
              { currency: "CNY", total_balance: available ? "2.50" : "0" },
            ],
          }),
        );
      }) as typeof fetch,
    );
    assert.equal(result.status, available ? "available" : "insufficient");
    assert.equal(header, `Bearer ${secret}`);
    assert.ok(!JSON.stringify(result).includes(secret));
  });
test("read failure never becomes a positive balance", async () => {
  const result = await readBalance(
    {
      get: (name) =>
        name === "credentials"
          ? { resolve: async () => ({ value: "fixture" }) }
          : undefined,
    },
    (async () => {
      throw Error("secret detail");
    }) as typeof fetch,
  );
  assert.deepEqual(result, {
    status: "unknown",
    accountKey: null,
    balances: [],
  });
});
test("Harness signed-in account adds recharge and bonus exactly without copying grants", async () => {
  const account = {
    getState: async () => ({ status: "credential-stored" }),
    getProfile: async () => ({
      status: "ready",
      value: { id: "private-account" },
    }),
    getBalance: async () => ({
      status: "ready",
      value: [{ currency: "CNY", balance: "0.1" }],
      bonusWallets: [{ currency: "CNY", balance: "0.2" }],
    }),
  };
  const result = await readBalance(
    { get: (name) => (name === "deepseekAccount" ? account : undefined) },
    (async () => {
      throw Error("must use native account service");
    }) as typeof fetch,
  );
  assert.equal(result.status, "available");
  assert.equal(result.balances[0]?.total, "0.3");
  assert.ok(!JSON.stringify(result).includes("private-account"));
  account.getBalance = async () => ({
    status: "failed",
    value: [],
    bonusWallets: [],
  });
  assert.equal(
    (
      await readBalance({
        get: (name) => (name === "deepseekAccount" ? account : undefined),
      })
    ).status,
    "unknown",
  );
});
test("API-key route never reads the signed-in account and account route never falls back", async () => {
  const ctx = {
    get: (name: string) =>
      name === "deepseekAccount"
        ? {
            getState: async () => ({ status: "credential-stored" }),
            getProfile: async () => {
              throw Error("wrong account");
            },
            getBalance: async () => {
              throw Error("wrong account");
            },
          }
        : name === "deepseekAuth"
          ? {
              authorize: async (request: unknown) => {
                const value = request as {
                  billing: string;
                  route: string;
                  destination: { url: string };
                };
                assert.equal(value.billing, "api-key");
                assert.equal(value.route, "deepseek-official");
                assert.equal(
                  value.destination.url,
                  "https://api.deepseek.com/user/balance",
                );
                return {
                  kind: "api-key",
                  headers: {
                    authorization: "Bearer configured-reference-fixture",
                  },
                };
              },
            }
          : {
              resolve: async () => {
                throw Error("must use configured native auth reference");
              },
            },
  };
  const result = await readBalance(
    ctx,
    (async () =>
      new Response(
        JSON.stringify({
          is_available: false,
          balance_infos: [{ currency: "USD", total_balance: "0" }],
        }),
      )) as typeof fetch,
    "deepseek-official",
  );
  assert.equal(result.status, "insufficient");
  assert.equal(
    (await readBalance({ get: () => undefined }, undefined, "deepseek-account"))
      .status,
    "unknown",
  );
});

for (const amount of ["0", "0.00", "-0.10"])
 test(`successful API response with ${amount} is insufficient`, async () => {
  const row=await readBalance({get:name=>name==="credentials"?{resolve:async()=>({value:"fixture"})}:undefined},
   (async()=>new Response(JSON.stringify({is_available:true,balance_infos:[{currency:"CNY",total_balance:amount}]}))) as typeof fetch)
  assert.equal(row.status,"insufficient");assert.ok(row.accountKey);assert.equal(row.balances[0]?.total,amount)
 })

test("official authorization header accepts standard HTTP casing", async () => {
  const result = await readBalance({
    get: name => name === "deepseekAuth" ? {
      authorize: async () => ({ kind: "api-key", headers: { Authorization: "Bearer fixture" } }),
    } : undefined,
  }, async () => Response.json({
    is_available: true, balance_infos: [{currency:"CNY",total_balance:"12"}],
  }), "deepseek-official");
  assert.equal(result.status, "available");
});
