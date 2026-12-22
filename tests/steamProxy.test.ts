import assert from "node:assert/strict";
import { test } from "node:test";
import { clearOwnSteamProxy, reconcileSteamProxyOnLoad } from "../src/steamProxy.ts";

const OURS = { proxy_mode: 2, address: "127.0.0.1", port: 1081 };
const OFF = { proxy_mode: 0, address: "", port: 0 };
const FOREIGN = { proxy_mode: 2, address: "10.0.0.5", port: 3128 };

// In-memory Steam network settings.
function fakeSteam(initial: object) {
  const steam = {
    info: { ...initial } as Record<string, unknown>,
    SetProxyInfo(proxy_mode: number, address: string, port: number) {
      steam.info = { proxy_mode, address, port };
    },
    async GetProxyInfo() {
      return steam.info;
    },
  };
  return steam;
}

function reconcile(steam: ReturnType<typeof fakeSteam>, states: object[], cancelled = false) {
  let i = 0;
  return reconcileSteamProxyOnLoad({
    bridge: steam,
    getState: async () => {
      const state = states[Math.min(i++, states.length - 1)];
      if (state instanceof Error) throw state;
      return state;
    },
    apply: async (enabled) =>
      enabled ? steam.SetProxyInfo(2, "127.0.0.1", 1081) : steam.SetProxyInfo(0, "", 0),
    wait: async () => {},
    isCancelled: () => cancelled,
  });
}

test("unload turns off the Steam proxy set by the plugin", async () => {
  const steam = fakeSteam(OURS);
  await clearOwnSteamProxy(steam);
  assert.deepEqual(steam.info, OFF);
});

test("unload keeps a proxy the user configured themselves", async () => {
  const steam = fakeSteam(FOREIGN);
  await clearOwnSteamProxy(steam);
  assert.deepEqual(steam.info, FOREIGN);
});

test("unload still turns the proxy off when Steam cannot report it", async () => {
  const steam = fakeSteam(OURS);
  steam.GetProxyInfo = async () => {
    throw new Error("unavailable");
  };
  await clearOwnSteamProxy(steam);
  assert.deepEqual(steam.info, OFF);
});

test("unload tolerates a missing Steam API", async () => {
  await clearOwnSteamProxy(null);
});

test("load restores the Steam proxy once the enabled backend is running", async () => {
  const steam = fakeSteam(OFF);
  await reconcile(steam, [
    new Error("backend not ready"),
    { enabled: true, status: "Stopped" },
    { enabled: true, status: "Running" },
  ]);
  assert.deepEqual(steam.info, OURS);
});

test("load clears our leftover Steam proxy when the plugin is off", async () => {
  const steam = fakeSteam(OURS);
  await reconcile(steam, [{ enabled: false, status: "Stopped" }]);
  assert.deepEqual(steam.info, OFF);
});

test("load keeps a user proxy when the plugin is off", async () => {
  const steam = fakeSteam(FOREIGN);
  await reconcile(steam, [{ enabled: false, status: "Stopped" }]);
  assert.deepEqual(steam.info, FOREIGN);
});

test("load does nothing after the plugin was unloaded", async () => {
  const steam = fakeSteam(OFF);
  await reconcile(steam, [{ enabled: true, status: "Running" }], true);
  assert.deepEqual(steam.info, OFF);
});
