#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

ZIP_PATH="release/Truffle-Proxy-decky-stable-v97.zip"
TEST_URI='vless://11111111-1111-4111-8111-111111111111@example.com:443?security=reality&type=xhttp&path=%2Ftest&sni=example.com&fp=chrome&pbk=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA&sid=0123456789abcdef#Preflight'

echo '[1/5] Python syntax check'
python3 -m py_compile main.py

echo '[2/5] Backend smoke test'
TMP_SETTINGS_DIR="$(mktemp -d)"
DECKY_PLUGIN_SETTINGS_DIR="$TMP_SETTINGS_DIR" python3 - <<PY
import asyncio
from main import Plugin

TEST_URI = "${TEST_URI}"

async def run():
    p = Plugin()
    add = await p.add_profile(TEST_URI)
    assert add.get('ok'), add
    pid = add.get('profile', {}).get('id')
    assert pid, add

    listed = await p.list_profiles()
    assert listed.get('ok'), listed
    assert len(listed.get('profiles', [])) == 1, listed

    active = await p.set_active_profile(pid)
    assert active.get('ok'), active

    state = await p.get_state()
    assert state.get('ok'), state
    assert state.get('activeProfileId') == pid, state

    steam_on = await p.sync_steam_proxy_state({
        'available': True,
        'requestedEnabled': True,
        'applied': True,
        'proxyMode': 2,
        'address': '127.0.0.1',
        'port': 1081,
    })
    assert steam_on.get('ok'), steam_on
    assert steam_on.get('steamClientProxyApplied') is True, steam_on

    steam_off = await p.sync_steam_proxy_state({
        'available': True,
        'requestedEnabled': False,
        'applied': False,
        'proxyMode': 0,
        'address': '',
        'port': 0,
    })
    assert steam_off.get('ok'), steam_off
    assert steam_off.get('steamClientProxyApplied') is False, steam_off

    delete = await p.delete_profile(pid)
    assert delete.get('ok'), delete

asyncio.run(run())
print('backend smoke ok')
PY
rm -rf "$TMP_SETTINGS_DIR"

echo '[3/5] Regression tests'
./scripts/run-tests.sh

echo '[4/5] Frontend bridge check'
for pattern in "SetProxyInfo" "GetProxyInfo" "sync_steam_proxy_state" "Truffle Proxy"; do
    grep -n "$pattern" dist/index.js > /dev/null
done
if grep -n "decky-frontend-lib" src/index.tsx dist/index.js > /dev/null; then
    echo 'Deprecated decky-frontend-lib import found' >&2
    exit 1
fi

echo '[5/5] Release zip check'
[ -f "$ZIP_PATH" ]
unzip -l "$ZIP_PATH" | grep "truffle-proxy/dist/index.js" > /dev/null

echo 'Preflight OK'
