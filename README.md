![Truffle Proxy: one-toggle VLESS + REALITY proxy for your handheld](docs/banner.webp)

# Truffle Proxy (Decky Loader)

Decky plugin for VLESS + REALITY with local Xray listeners:
- SOCKS5 `127.0.0.1:1080`
- HTTP proxy `127.0.0.1:1081`

The packaged Xray binary runs without TUN or root privileges. When available, the
frontend applies the local HTTP proxy through SteamUI's native
`SteamClient.System.Network` API and confirms the result with `GetProxyInfo()`.

## Fixed critical issue

The old frontend relied on deprecated bridge behavior (`serverApi.callPluginMethod` from legacy flow), so on modern Decky/SteamUI backend calls were unavailable.

This rebuild uses modern Decky source imports:
- `@decky/api`
- `@decky/ui`

And updates runtime bundle logic so backend methods are callable even when `serverApi` is not passed.

## Features

Main page:
- Toggle ON/OFF (`set_enabled`)
- Active profile selector (`set_active_profile`)
- Status text (`get_state`)
- Connection check (`test_proxy`)
- Honest Steam/Game Mode route status: `Connected` requires both a successful local
  proxy probe and confirmed Steam proxy state

Settings page:
- Add profile from pasted `vless://...` (`add_profile`)
- Quick paste from clipboard button (frontend helper)
- List profiles (`list_profiles`)
- Rename profile (`rename_profile`)
- Delete profile (`delete_profile`)

## Backend methods

`main.py` exposes:
- `get_state`
- `get_proxy_status`
- `list_profiles`
- `add_profile`
- `rename_profile`
- `delete_profile`
- `set_active_profile`
- `set_enabled`
- `sync_steam_proxy_state`
- `diagnose_network`
- `emergency_reset_network`
- `refresh_steam_network`
- `get_logs`
- `start_xray`
- `stop_xray`
- `start_proxy`
- `stop_proxy`

## Project structure

```text
truffle-proxy/
├── plugin.json
├── main.py
├── package.json
├── rollup.config.mjs
├── tsconfig.json
├── src/
│   └── index.tsx
├── dist/
│   └── index.js
└── bin/
    └── xray
```

## Build

```bash
npm install
npm run build
```

Run the regression tests with `./scripts/run-tests.sh`.

The Xray binary is not stored in the repository. Put a Linux x86-64 build of
[Xray-core](https://github.com/XTLS/Xray-core/releases) v26.2.6 or newer at `bin/xray`;
if it is missing, the plugin downloads v26.2.6 on first start.

## Install on Steam Deck

Download the ready-made zip from
[Releases](https://github.com/koffcheck/truffle-proxy/releases/latest), install it in
Decky Loader from the zip file, then open Truffle Proxy and add a VLESS profile.

To package it yourself:

1. Make sure `bin/xray` exists and is executable:
```bash
chmod +x bin/xray
```
2. Zip plugin folder so zip root contains plugin files.
3. In Decky Loader: install plugin from zip file.
4. Open Truffle Proxy and add a VLESS profile.

No manual Steam proxy configuration is required when the running SteamUI exposes
the native proxy methods. Diagnostics report `SteamClient API: Unavailable` when
that API is absent; in that case the plugin does not claim that Game Mode traffic
is routed.
