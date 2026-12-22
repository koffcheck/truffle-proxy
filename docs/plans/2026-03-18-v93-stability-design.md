# Truffle Proxy v93 Stability Design

> Goal: remove long-running backend degradation by reducing heavy polling and making state reads cheap.

Approved design:
- `get_state()` must return cached state and avoid repeated expensive external commands.
- external proxy check must not run automatically every 7 seconds anymore.
- real connection checks stay on: enable, profile switch, manual button.
- Wi-Fi and other secondary data may refresh on a slower timer/cached basis.
- version will be bumped to `v93`.
