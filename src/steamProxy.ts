export const STEAM_PROXY_DISABLED_MODE = 0;
export const STEAM_PROXY_MANUAL_MODE = 2;
export const STEAM_PROXY_HOST = "127.0.0.1";
export const STEAM_PROXY_HTTP_PORT = 1081;

export type SteamProxyInfo = {
  proxy_mode?: number;
  address?: string;
  port?: number;
  exclude_local?: boolean;
};

export type SteamNetworkBridge = {
  SetProxyInfo?: (mode: number, address: string, port: number, excludeLocal: boolean) => void;
  GetProxyInfo?: () => Promise<SteamProxyInfo>;
  ForceRefresh?: () => Promise<unknown>;
  ForceTestConnectivity?: () => void;
};

export type ReconcileDeps = {
  bridge: SteamNetworkBridge | null;
  getState: () => Promise<{ enabled?: boolean; status?: string }>;
  apply: (enabled: boolean) => Promise<unknown>;
  wait: () => Promise<void>;
  isCancelled: () => boolean;
};

const RECONCILE_ATTEMPTS = 60;

export function getSteamNetworkBridge(): SteamNetworkBridge | null {
  const maybeWindow = window as unknown as {
    SteamClient?: {
      System?: {
        Network?: SteamNetworkBridge;
      };
    };
  };
  return maybeWindow.SteamClient?.System?.Network || null;
}

export function isSteamProxyInfoApplied(info?: SteamProxyInfo | null): boolean {
  const address = String(info?.address || "").toLowerCase();
  return (
    Number(info?.proxy_mode) === STEAM_PROXY_MANUAL_MODE &&
    (address === STEAM_PROXY_HOST || address === "localhost") &&
    Number(info?.port || 0) === STEAM_PROXY_HTTP_PORT
  );
}

export function isSteamProxyInfoOff(info?: SteamProxyInfo | null): boolean {
  const mode = Number(info?.proxy_mode ?? STEAM_PROXY_DISABLED_MODE);
  return mode === STEAM_PROXY_DISABLED_MODE || !String(info?.address || "") || Number(info?.port || 0) === 0;
}

export function setSteamProxy(bridge: SteamNetworkBridge, enabled: boolean): void {
  bridge.SetProxyInfo?.(
    enabled ? STEAM_PROXY_MANUAL_MODE : STEAM_PROXY_DISABLED_MODE,
    enabled ? STEAM_PROXY_HOST : "",
    enabled ? STEAM_PROXY_HTTP_PORT : 0,
    true,
  );
}

/** Turns the Steam proxy off, unless Steam reports a proxy that is not ours. */
export async function clearOwnSteamProxy(bridge: SteamNetworkBridge | null): Promise<void> {
  if (!bridge?.SetProxyInfo) return;
  try {
    const info = await bridge.GetProxyInfo?.();
    if (info && !isSteamProxyInfoApplied(info)) return;
  } catch {
    // Unknown state: a dead local proxy would cut Steam off, so clear it anyway.
  }
  setSteamProxy(bridge, false);
}

/**
 * Brings the Steam proxy in line with the backend when the plugin loads, without
 * waiting for the panel to be opened: unloading (also on update) clears it.
 */
export async function reconcileSteamProxyOnLoad(deps: ReconcileDeps): Promise<void> {
  for (let attempt = 0; attempt < RECONCILE_ATTEMPTS && !deps.isCancelled(); attempt += 1) {
    try {
      const state = await deps.getState();
      if (deps.isCancelled()) return;
      if (!state.enabled) {
        await clearOwnSteamProxy(deps.bridge);
        return;
      }
      if (state.status === "Running") {
        await deps.apply(true);
        return;
      }
    } catch {
      // The backend is still starting.
    }
    await deps.wait();
  }
}
