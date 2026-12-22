# Truffle Proxy v96 Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Make v96 apply proxy through SteamUI's native Network API when available and report Game Mode routing honestly.

**Architecture:** Frontend calls `window.SteamClient.System.Network.SetProxyInfo()` from Game Mode after backend starts Xray, then syncs the observed SteamClient proxy state back to Python. Backend keeps Xray/KDE helpers, but Steam/Game Mode status is only treated as applied when SteamClient or Steam-owned state reports the local HTTP proxy.

**Tech Stack:** Decky frontend (`@decky/api`, `@decky/ui`, React/TypeScript), Python backend, Xray local SOCKS/HTTP proxy.

---

### Task 1: Add SteamClient proxy bridge in frontend

**Files:**
- Modify: `src/index.tsx`

**Steps:**
1. Add TypeScript types for `SteamClient.System.Network` proxy methods.
2. Add helper to set proxy on/off with mode `2` for manual proxy and mode `0` for disabled.
3. Add backend callable `sync_steam_proxy_state`.
4. Wrap toggle, profile switching, refresh, and emergency reset with SteamClient proxy apply/clear.
5. Remove duplicate large `PanelSection` proxy title while keeping the toggle label.

### Task 2: Add SteamClient state sync in backend

**Files:**
- Modify: `main.py`

**Steps:**
1. Add runtime fields for SteamClient availability and proxy info.
2. Add callable `sync_steam_proxy_state`.
3. Include SteamClient state in `_steam_proxy_payload`, diagnostics, and connection-state decisions.
4. Improve Steam proxy config scanning to detect split host/port in `proxyconfig.vdf`.
5. Keep KDE/environment helpers separate and never use them as proof that Steam traffic is proxied.

### Task 3: Version, build, package

**Files:**
- Modify: `package.json`
- Modify: `scripts/preflight.sh`
- Create: `release/Truffle-Proxy-decky-stable-v96.zip`

**Steps:**
1. Bump visible version to v96 and npm version to 2.2.96.
2. Build frontend.
3. Package same zip layout as v95.
4. Run syntax, typecheck, build, and preflight.
