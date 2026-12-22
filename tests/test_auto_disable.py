import asyncio
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from main import Plugin  # noqa: E402

TEST_URI = (
    "vless://11111111-1111-4111-8111-111111111111@example.com:443"
    "?security=reality&type=tcp&sni=example.com&fp=chrome&pbk=AAAA&sid=01#Test"
)


class AutoDisableTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        env = mock.patch.dict(
            os.environ, {"HOME": str(root), "DECKY_PLUGIN_SETTINGS_DIR": str(root / "settings")}
        )
        env.start()
        self.addCleanup(env.stop)

        self.plugin = Plugin()
        # A real long-running process stands in for Xray.
        fake_xray = root / "xray"
        fake_xray.write_text(
            '#!/bin/sh\n[ "$1" = version ] && echo "Xray 26.2.6" && exit 0\nexec sleep 30\n',
            encoding="utf-8",
        )
        fake_xray.chmod(0o755)
        self.plugin.xray_bin = fake_xray
        self.plugin._ensure_xray = lambda profile=None: None
        # Keep the test away from systemd, D-Bus (hangs for seconds off-Deck) and the network.
        self.plugin._signal_proxy_reload = lambda: None
        self.plugin._ensure_network_guard = lambda: None
        self.plugin._start_uninstall_grace_proxy = lambda seconds=600: None

        async def reachable(timeout_seconds=0):
            return {"ok": True}

        self.plugin._probe_proxy_connectivity = reachable
        # The stand-in opens no ports; real ones would clash between parallel tests.
        self.plugin._wait_proxy_ready = reachable
        self.plugin.auto_disable_check_interval = 0.02

        added = await self.plugin.add_profile(TEST_URI)
        await self.plugin.set_active_profile(added["profile"]["id"])
        self.plugin.enabled = True
        self.plugin.auto_disable_after_60m = True
        # The one-time post-install fix has already run on this device.
        self.plugin.startup_smart_fix_state_version = self.plugin.startup_smart_fix_version

    async def asyncTearDown(self):
        await self.plugin._unload()

    async def wait_until_disabled(self):
        for _ in range(100):
            if not self.plugin.enabled and not self.plugin.action_lock.locked():
                return
            await asyncio.sleep(0.03)

    async def test_expired_timer_disables_proxy_without_any_ui_request(self):
        await self.plugin._main()
        self.assertEqual(self.plugin.runtime_mode, "proxy")

        self.plugin.auto_disable_deadline = time.time() - 1
        await self.wait_until_disabled()

        self.assertFalse(self.plugin.enabled)
        # Steam may still point at the local port, so it must stay served.
        self.assertEqual(self.plugin.runtime_mode, "direct")
        self.assertTrue(self.plugin._is_running())
        self.assertTrue((await self.plugin.get_state())["autoDisabledReason"])

    async def test_state_request_after_expiry_does_not_kill_local_listener(self):
        await self.plugin._main()
        self.plugin.auto_disable_deadline = time.time() - 1
        await self.plugin.get_state()
        self.assertTrue(self.plugin._is_running())

    async def test_proxy_stays_on_before_deadline(self):
        await self.plugin._main()
        await asyncio.sleep(0.2)
        self.assertTrue(self.plugin.enabled)
        self.assertEqual(self.plugin.runtime_mode, "proxy")
        self.assertGreater(self.plugin.auto_disable_deadline, time.time() + 3000)

    async def test_expired_timer_waits_for_user_action_in_progress(self):
        await self.plugin._main()
        async with self.plugin.action_lock:
            self.plugin.auto_disable_deadline = time.time() - 1
            await asyncio.sleep(0.1)
            # The user has just re-enabled the proxy: a fresh hour starts.
            self.plugin.auto_disable_deadline = time.time() + 3600
        await asyncio.sleep(0.1)
        self.assertTrue(self.plugin.enabled)

    async def test_proxy_status_leaves_notices_for_the_panel(self):
        self.plugin.startup_notice = "notice"
        status = await self.plugin.get_proxy_status()
        self.assertEqual((status["enabled"], status["status"]), (True, "Stopped"))
        self.assertEqual((await self.plugin.get_state())["startupNotice"], "notice")

    async def test_unload_stops_background_timer(self):
        before = asyncio.all_tasks()
        await self.plugin._main()
        self.assertEqual(len(asyncio.all_tasks() - before), 1)
        await self.plugin._unload()
        self.assertEqual(asyncio.all_tasks() - before, set())


if __name__ == "__main__":
    unittest.main()
