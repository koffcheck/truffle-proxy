import asyncio
import base64
import json
import os
import platform
import re
import shutil
import ssl
import stat
import subprocess
import socket
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, unquote, urlparse
from urllib.request import urlopen
from zipfile import ZipFile


class Plugin:
    def __init__(self):
        self.plugin_dir = Path(os.environ.get("DECKY_PLUGIN_DIR", Path(__file__).resolve().parent))
        self.data_dir = Path(os.environ.get("DECKY_PLUGIN_SETTINGS_DIR", self.plugin_dir / "data"))
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.profiles_path = self.data_dir / "profiles.json"
        self.state_path = self.data_dir / "state.json"
        self.config_path = self.data_dir / "config.json"
        # Use settings dir as runtime location (writable on Steam Deck).
        self.runtime_bin_dir = self.data_dir / "bin"
        self.xray_bin = self.runtime_bin_dir / "xray"
        self.socks_host = "127.0.0.1"
        self.socks_port = 1080
        self.http_port = 1081
        self.grace_pid_path = self.data_dir / "grace.pid"
        self.grace_config_path = self.data_dir / "grace_direct_config.json"
        # Optional bundled binary inside plugin folder (can be read-only).
        self.bundled_xray_bin = self.plugin_dir / "bin" / "xray"
        # Keep modern Xray version by default because REALITY + XHTTP/SplitHTTP
        # requires newer core than legacy 1.8.x.
        self.xray_version = "26.2.6"
        self.required_xray_version = tuple(int(part) for part in self.xray_version.split("."))

        self.process: Optional[subprocess.Popen] = None
        self.process_lock = threading.Lock()
        self.log_buffer = deque(maxlen=200)
        self.log_thread: Optional[threading.Thread] = None
        self.action_lock = asyncio.Lock()
        self.proxy_probe_lock = asyncio.Lock()
        self.runtime_mode = "stopped"
        self.traffic_base_rx: Optional[int] = None
        self.traffic_base_tx: Optional[int] = None
        self.connected_since: Optional[float] = None

        self.status = "Stopped"
        self.error: Optional[str] = None
        self.active_profile_id: Optional[str] = None
        self.profiles: List[Dict[str, Any]] = []
        preferred_home = Path("/home/deck")
        self.home_dir = preferred_home if preferred_home.exists() else Path(os.environ.get("HOME", str(Path.home())))
        self.kioslaverc_path = self.home_dir / ".config" / "kioslaverc"
        self.kioslaverc_backup_path = self.data_dir / "kioslaverc.backup"
        self.env_proxy_path = self.home_dir / ".config" / "environment.d" / "90-black-lollipop-proxy.conf"
        self.steam_proxyconfig_backup_path = self.data_dir / "steam_proxyconfig.backup.json"
        self.guard_script_path = self.home_dir / ".local" / "bin" / "truffle_proxy_guard.py"
        self.guard_service_name = "truffle-proxy-guard.service"
        self.guard_service_path = self.home_dir / ".config" / "systemd" / "user" / self.guard_service_name
        self.guard_timer_name = "truffle-proxy-guard.timer"
        self.guard_timer_path = self.home_dir / ".config" / "systemd" / "user" / self.guard_timer_name
        self.desktop_proxy_applied = False
        self.desktop_proxy_error: Optional[str] = None
        self.system_proxy_applied = False
        self.system_proxy_error: Optional[str] = None
        self.steam_proxy_configured = False
        self.steam_proxy_observed = False
        self.steam_proxy_source = ""
        self.steam_proxy_error: Optional[str] = None
        self.steam_proxy_checked_at = 0.0
        self.steam_client_available = False
        self.steam_client_proxy_applied = False
        self.steam_client_proxy_mode: Optional[int] = None
        self.steam_client_proxy_address = ""
        self.steam_client_proxy_port: Optional[int] = None
        self.steam_client_proxy_error: Optional[str] = None
        self.steam_client_proxy_checked_at = 0.0
        self.last_apply_attempt_at = 0.0
        self.last_apply_error: Optional[str] = None
        self.enabled = False
        self.connection_state = "Off"
        self.connection_ip = ""
        self.connection_error: Optional[str] = None
        self.connection_checked_at = 0.0
        self.local_proxy_probe_ok = False
        self.local_proxy_probe_mode = ""
        self.local_proxy_probe_ip = ""
        self.local_proxy_probe_error: Optional[str] = None
        self.local_proxy_probe_checked_at = 0.0
        self.play_count_bypass_enabled = True
        self.steam_downloads_direct = False
        self.auto_disable_after_60m = False
        self.start_off_after_reboot = False
        self.auto_disable_deadline: Optional[float] = None
        self.auto_disabled_reason: Optional[str] = None
        self.auto_disable_check_interval = 15.0
        self.auto_disable_task: Optional[asyncio.Task] = None
        self.startup_notice: Optional[str] = None
        self.startup_smart_fix_version = 1
        self.startup_smart_fix_state_version = 0
        self.ui_language = "ru"
        self.cached_wifi_ssid = ""
        self.cached_wifi_checked_at = 0.0
        self.wifi_cache_ttl_seconds = 30.0
        self.cached_steam_proxy_state: Dict[str, Any] = {}
        self.cached_steam_checked_at = 0.0
        self.steam_cache_ttl_seconds = 12.0
        self.play_count_bypass_domains = [
            "domain:api.steampowered.com",
            "domain:partner.steam-api.com",
        ]
        self.steam_download_bypass_domains = [
            "domain:steamcontent.com",
            "domain:content.steampowered.com",
            "domain:client-download.steampowered.com",
            "domain:cdn.steampowered.com",
            "domain:steamcdn-a.akamaihd.net",
            "domain:steamstatic.com",
            "domain:steampowered.com",
            "domain:steamserver.net",
            "domain:steamusercontent.com",
            "domain:valve.net",
        ]

        self._load_profiles()
        self._load_state()
        self._sync_desktop_proxy_state(self._detect_system_proxy())
        self._discover_steam_proxy_state(force=True)

    def _system_cmd_env(self) -> Dict[str, str]:
        env = dict(os.environ)
        # Decky runtime may inject /tmp/_MEI* libraries which can break
        # system binaries (curl/wget/zbarimg) via OpenSSL version mismatch.
        for key in (
            "LD_LIBRARY_PATH",
            "PYTHONHOME",
            "PYTHONPATH",
            "PYTHONEXECUTABLE",
            "PYTHONNOUSERSITE",
            "PYTHONUSERBASE",
            "_MEIPASS2",
        ):
            env.pop(key, None)
        # Ensure desktop/session tools (clipboard, dbus helpers) have baseline env
        # even when plugin backend starts without a full interactive shell.
        env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        env.setdefault("WAYLAND_DISPLAY", "wayland-0")
        env.setdefault("DISPLAY", ":0")
        return env

    def _sync_desktop_proxy_state(self, applied: bool, error: Optional[str] = None):
        self.desktop_proxy_applied = bool(applied)
        self.desktop_proxy_error = error
        # Compatibility alias for older frontend/builds.
        self.system_proxy_applied = self.desktop_proxy_applied
        self.system_proxy_error = self.desktop_proxy_error

    def _safe_int(self, value: Any) -> Optional[int]:
        try:
            if value is None:
                return None
            return int(value)
        except (TypeError, ValueError):
            return None

    def _steam_proxy_payload(self) -> Dict[str, Any]:
        applied = bool(self.steam_client_proxy_applied or self.steam_proxy_observed)
        return {
            "desktopProxyApplied": self.desktop_proxy_applied,
            "desktopProxyError": self.desktop_proxy_error,
            "steamProxyApplied": applied,
            "steamProxyConfigured": self.steam_proxy_configured,
            "steamProxyObserved": self.steam_proxy_observed,
            "steamProxySource": self.steam_proxy_source,
            "steamProxyError": self.steam_proxy_error,
            "steamProxyCheckedAt": self.steam_proxy_checked_at or None,
            "steamClientAvailable": self.steam_client_available,
            "steamClientProxyApplied": self.steam_client_proxy_applied,
            "steamClientProxyMode": self.steam_client_proxy_mode,
            "steamClientProxyAddress": self.steam_client_proxy_address,
            "steamClientProxyPort": self.steam_client_proxy_port,
            "steamClientProxyError": self.steam_client_proxy_error,
            # Compatibility alias for older frontend/builds.
            "systemProxyApplied": self.desktop_proxy_applied,
            "systemProxyError": self.desktop_proxy_error,
        }

    def _connection_payload(self) -> Dict[str, Any]:
        return {
            "connectionState": self.connection_state,
            "connectionIp": self.connection_ip,
            "connectionError": self.connection_error,
            "connectionCheckedAt": self.connection_checked_at or None,
            "localProxyRunning": bool(self._is_running() and self.runtime_mode == "proxy"),
        }

    def _clear_connection_status(self):
        self.connection_state = "Off"
        self.connection_ip = ""
        self.connection_error = None
        self.connection_checked_at = 0.0
        self.local_proxy_probe_ok = False
        self.local_proxy_probe_mode = ""
        self.local_proxy_probe_ip = ""
        self.local_proxy_probe_error = None
        self.local_proxy_probe_checked_at = 0.0

    def _set_connection_checking(self):
        if self.enabled and self._is_running() and self.runtime_mode == "proxy":
            self.connection_state = "Checking"
            self.connection_ip = ""
            self.connection_error = None
            self.connection_checked_at = time.time()
        else:
            self._clear_connection_status()

    def _set_connection_from_probe(self, result: Dict[str, Any]):
        self.local_proxy_probe_checked_at = time.time()
        mode = str(result.get("mode", "") or "")
        ok = bool(result.get("ok"))
        ip = str(result.get("ip", "") or "")
        error = str(result.get("error", "") or "").strip()
        self.local_proxy_probe_ok = ok
        self.local_proxy_probe_mode = mode
        self.local_proxy_probe_ip = ip
        self.local_proxy_probe_error = error or None
        self._refresh_connection_state(force_steam=True)

    def _refresh_connection_state(self, force_steam: bool = False):
        self.connection_checked_at = self.local_proxy_probe_checked_at or time.time()
        if not (self.enabled and self._is_running() and self.runtime_mode == "proxy"):
            self.connection_state = "Off"
            self.connection_ip = ""
            self.connection_error = None
            return

        steam_state = self._discover_steam_proxy_state(force=force_steam)
        self.connection_checked_at = max(
            self.connection_checked_at,
            float(steam_state.get("checkedAt", 0.0) or 0.0),
        )

        if not self.local_proxy_probe_checked_at:
            self.connection_state = "Checking"
            self.connection_ip = ""
            self.connection_error = None
            return

        if self.local_proxy_probe_ok and (self.steam_client_proxy_applied or self.steam_proxy_observed):
            self.connection_state = "Connected"
            self.connection_ip = self.local_proxy_probe_ip
            self.connection_error = None
            return

        self.connection_state = "Disconnected"
        self.connection_ip = ""
        if not self.local_proxy_probe_ok:
            self.connection_error = self.local_proxy_probe_error or "Local proxy route is not confirmed"
            return

        self.connection_error = "Local proxy works, but Steam/Game Mode proxy is not applied"

    def _read_total_traffic_bytes(self) -> tuple[int, int]:
        if platform.system().lower() != "linux":
            return (0, 0)

        proc_path = Path("/proc/net/dev")
        if not proc_path.exists():
            return (0, 0)

        rx_total = 0
        tx_total = 0
        try:
            lines = proc_path.read_text(encoding="utf-8", errors="ignore").splitlines()
            for line in lines[2:]:
                if ":" not in line:
                    continue
                iface, values = line.split(":", 1)
                iface_name = iface.strip()
                if not iface_name or iface_name == "lo":
                    continue
                parts = values.split()
                if len(parts) < 16:
                    continue
                rx_total += int(parts[0])
                tx_total += int(parts[8])
        except Exception:
            return (0, 0)
        return (rx_total, tx_total)

    def _reset_traffic_baseline(self):
        self.traffic_base_rx = None
        self.traffic_base_tx = None
        self.connected_since = None
        self.auto_disable_deadline = None

    def _set_traffic_baseline(self):
        rx, tx = self._read_total_traffic_bytes()
        self.traffic_base_rx = rx
        self.traffic_base_tx = tx
        if self.runtime_mode == "proxy" and self.connected_since is None:
            self.connected_since = time.time()
        if self.runtime_mode == "proxy" and self.auto_disable_after_60m:
            self.auto_disable_deadline = time.time() + 3600

    def _get_traffic_delta(self) -> tuple[int, int]:
        if not self._is_running() or self.runtime_mode != "proxy":
            return (0, 0)
        current_rx, current_tx = self._read_total_traffic_bytes()
        if self.traffic_base_rx is None or self.traffic_base_tx is None:
            self.traffic_base_rx = current_rx
            self.traffic_base_tx = current_tx
            return (0, 0)
        delta_rx = max(0, current_rx - self.traffic_base_rx)
        delta_tx = max(0, current_tx - self.traffic_base_tx)
        return (delta_rx, delta_tx)

    def _get_uptime_seconds(self) -> int:
        if not self._is_running() or self.runtime_mode != "proxy" or self.connected_since is None:
            return 0
        return max(0, int(time.time() - self.connected_since))

    def _is_local_listener_alive(self, port: int, timeout: float = 0.35) -> bool:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        try:
            sock.connect((self.socks_host, int(port)))
            return True
        except Exception:
            return False
        finally:
            try:
                sock.close()
            except Exception:
                pass

    def _runtime_probe(self) -> Dict[str, Any]:
        running = self._is_running() and self.runtime_mode == "proxy"
        socks_ready = self._is_local_listener_alive(self.socks_port)
        http_ready = self._is_local_listener_alive(self.http_port)
        desktop_proxy = self._detect_system_proxy()
        self._sync_desktop_proxy_state(desktop_proxy, self.desktop_proxy_error)
        steam_state = self._discover_steam_proxy_state(force=False)

        error: Optional[str] = None
        if not running:
            error = "Xray process is not running"
        elif not socks_ready or not http_ready:
            missing: List[str] = []
            if not socks_ready:
                missing.append(str(self.socks_port))
            if not http_ready:
                missing.append(str(self.http_port))
            error = f"Local proxy port is not ready: {', '.join(missing)}"

        return {
            "ok": running and socks_ready and http_ready,
            "running": running,
            "socksReady": socks_ready,
            "httpReady": http_ready,
            "desktopProxyApplied": desktop_proxy,
            "steamProxyConfigured": bool(steam_state.get("configured")),
            "steamProxyObserved": bool(steam_state.get("observed")),
            "steamProxySource": str(steam_state.get("source", "") or ""),
            "steamClientAvailable": self.steam_client_available,
            "steamClientProxyApplied": self.steam_client_proxy_applied,
            "steamClientProxyMode": self.steam_client_proxy_mode,
            "steamClientProxyAddress": self.steam_client_proxy_address,
            "steamClientProxyPort": self.steam_client_proxy_port,
            "steamClientProxyError": self.steam_client_proxy_error,
            "error": error,
        }

    def _get_active_wifi_ssid(self) -> str:
        try:
            result = subprocess.run(
                ["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi"],
                check=False,
                capture_output=True,
                text=True,
                timeout=5,
                env=self._system_cmd_env(),
            )
            if result.returncode != 0:
                return ""
            for raw in (result.stdout or "").splitlines():
                line = raw.strip()
                if not line:
                    continue
                if line.startswith("yes:"):
                    return line[4:].strip()
            return ""
        except Exception:
            return ""

    def _get_cached_wifi_ssid(self, force: bool = False) -> str:
        now = time.time()
        if not force and self.cached_wifi_checked_at and (now - self.cached_wifi_checked_at) < self.wifi_cache_ttl_seconds:
            return self.cached_wifi_ssid

        self.cached_wifi_ssid = self._get_active_wifi_ssid()
        self.cached_wifi_checked_at = now
        return self.cached_wifi_ssid

    def _steam_proxy_match_strings(self) -> List[str]:
        return [
            f"{self.socks_host}:{self.socks_port}",
            f"{self.socks_host}:{self.http_port}",
            f"{self.socks_host} {self.socks_port}",
            f"{self.socks_host} {self.http_port}",
            f"socks5://{self.socks_host}:{self.socks_port}",
            f"socks5h://{self.socks_host}:{self.socks_port}",
            f"http://{self.socks_host}:{self.http_port}",
            f"https://{self.socks_host}:{self.http_port}",
        ]

    def _text_has_local_proxy_reference(self, text: str) -> bool:
        lowered = (text or "").lower()
        if not lowered:
            return False
        return any(token.lower() in lowered for token in self._steam_proxy_match_strings())

    def _steam_root_candidates(self) -> List[Path]:
        candidates = [
            self.home_dir / ".steam" / "steam",
            self.home_dir / ".steam" / "root",
            self.home_dir / ".local" / "share" / "Steam",
        ]
        unique: List[Path] = []
        seen: set[str] = set()
        for candidate in candidates:
            key = str(candidate)
            if key in seen:
                continue
            seen.add(key)
            unique.append(candidate)
        return unique

    def _steam_config_file_candidates(self) -> List[Path]:
        candidates: List[Path] = []
        seen: set[str] = set()

        def add(path: Path):
            key = str(path)
            if key in seen:
                return
            seen.add(key)
            candidates.append(path)

        for root in self._steam_root_candidates():
            config_dir = root / "config"
            add(config_dir / "proxyconfig.vdf")
            add(config_dir / "config.vdf")
            add(config_dir / "registry.vdf")
            add(config_dir / "steam_dev.cfg")
            add(config_dir / "loginusers.vdf")
            add(config_dir / "htmlcache" / "Local State")
            add(config_dir / "cef_user_data" / "Local State")

            userdata_dir = root / "userdata"
            if userdata_dir.exists():
                try:
                    for child in userdata_dir.iterdir():
                        if not child.is_dir():
                            continue
                        add(child / "config" / "localconfig.vdf")
                        add(child / "config" / "sharedconfig.vdf")
                except Exception:
                    pass

        return candidates

    def _steam_proxyconfig_candidates(self) -> List[Path]:
        candidates: List[Path] = []
        seen: set[str] = set()

        for root in self._steam_root_candidates():
            path = root / "config" / "proxyconfig.vdf"
            key = str(path)
            if key in seen:
                continue
            seen.add(key)
            candidates.append(path)

        return candidates

    def _steam_proxyconfig_text(self, enabled: bool) -> str:
        # Steam/Game Mode's own proxy UI stores this in proxyconfig.vdf.
        # mode 2 is the manually specified proxy mode observed in Steam proxy config.
        mode = "2" if enabled else "0"
        address = self.socks_host if enabled else ""
        port = str(self.http_port if enabled else 0)
        exclude_local = "1"
        return (
            '"proxyconfig"\n'
            "{\n"
            f'\t"proxy_mode"\t\t"{mode}"\n'
            f'\t"proxy_address"\t\t"{address}"\n'
            f'\t"proxy_port"\t\t"{port}"\n'
            f'\t"proxy_exclude_local"\t\t"{exclude_local}"\n'
            "}\n"
        )

    def _backup_steam_proxyconfig_if_needed(self, path: Path):
        if self.steam_proxyconfig_backup_path.exists():
            return
        if not path.exists():
            return
        try:
            self.steam_proxyconfig_backup_path.parent.mkdir(parents=True, exist_ok=True)
            self.steam_proxyconfig_backup_path.write_text(
                json.dumps(
                    {
                        "path": str(path),
                        "content": path.read_text(encoding="utf-8", errors="ignore"),
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        except Exception as e:
            self._append_log(f"[steam-proxy] backup warning: {e}")

    def _write_steam_proxyconfig(self, enabled: bool):
        paths = self._steam_proxyconfig_candidates()
        if not paths:
            return

        target_paths: List[Path] = []
        for path in paths:
            if path.exists() or path.parent.exists():
                target_paths.append(path)

        if not target_paths:
            target_paths = [paths[0]]

        content = self._steam_proxyconfig_text(enabled)
        for path in target_paths:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                if enabled:
                    self._backup_steam_proxyconfig_if_needed(path)
                path.write_text(content, encoding="utf-8")
            except Exception as e:
                self._append_log(f"[steam-proxy] write {path} warning: {e}")

        self.cached_steam_proxy_state = {}
        self.cached_steam_checked_at = 0.0

    def _clear_steam_proxyconfig(self):
        restored_path: Optional[str] = None
        try:
            if self.steam_proxyconfig_backup_path.exists():
                backup = json.loads(self.steam_proxyconfig_backup_path.read_text(encoding="utf-8", errors="ignore"))
                backup_path = Path(str(backup.get("path") or ""))
                backup_content = str(backup.get("content") or "")
                if backup_path:
                    backup_path.parent.mkdir(parents=True, exist_ok=True)
                    backup_path.write_text(backup_content, encoding="utf-8")
                    restored_path = str(backup_path)
                self.steam_proxyconfig_backup_path.unlink(missing_ok=True)
        except Exception as e:
            self._append_log(f"[steam-proxy] restore warning: {e}")

        off_content = self._steam_proxyconfig_text(False)
        for path in self._steam_proxyconfig_candidates():
            try:
                if restored_path and str(path) == restored_path:
                    continue
                if not path.exists() and not path.parent.exists():
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(off_content, encoding="utf-8")
            except Exception as e:
                self._append_log(f"[steam-proxy] clear {path} warning: {e}")

        self.cached_steam_proxy_state = {}
        self.cached_steam_checked_at = 0.0

    def _scan_steam_proxy_files(self) -> Dict[str, Any]:
        matches: List[str] = []
        for candidate in self._steam_config_file_candidates():
            try:
                if not candidate.exists() or not candidate.is_file():
                    continue
                if candidate.stat().st_size > 2 * 1024 * 1024:
                    continue
                content = candidate.read_text(encoding="utf-8", errors="ignore")
                if self._text_has_local_proxy_reference(content):
                    matches.append(str(candidate))
            except Exception:
                continue

        return {
            "configured": bool(matches),
            "source": ", ".join(matches[:3]),
            "matches": matches,
        }

    def _scan_steam_process_proxy_state(self) -> Dict[str, Any]:
        if platform.system().lower() != "linux":
            return {"configured": False, "source": "", "pids": []}

        process_sources: List[str] = []
        steam_pids: set[int] = set()

        try:
            result = subprocess.run(
                ["ps", "-eww", "-o", "pid=,comm=,args="],
                check=False,
                capture_output=True,
                text=True,
                timeout=8,
                env=self._system_cmd_env(),
            )
            if result.returncode == 0:
                for raw in (result.stdout or "").splitlines():
                    line = raw.strip()
                    if not line:
                        continue
                    parts = line.split(None, 2)
                    if len(parts) < 2:
                        continue
                    try:
                        pid = int(parts[0])
                    except Exception:
                        continue
                    comm = parts[1].lower()
                    args = parts[2] if len(parts) > 2 else ""
                    args_lower = args.lower()
                    if "steam" not in comm and "steam" not in args_lower:
                        continue
                    steam_pids.add(pid)
                    if self._text_has_local_proxy_reference(args):
                        process_sources.append(f"args:{comm}:{pid}")
        except Exception:
            pass

        for pid in sorted(steam_pids):
            environ_path = Path("/proc") / str(pid) / "environ"
            try:
                if not environ_path.exists():
                    continue
                environ_text = environ_path.read_bytes().decode("utf-8", errors="ignore").replace("\x00", "\n")
                if not self._text_has_local_proxy_reference(environ_text):
                    continue
                if not re.search(r"(^|\n)(ALL_PROXY|all_proxy|HTTP_PROXY|http_proxy|HTTPS_PROXY|https_proxy)=", environ_text):
                    continue
                process_sources.append(f"env:{pid}")
            except Exception:
                continue

        return {
            "configured": bool(process_sources),
            "source": ", ".join(process_sources[:4]),
            "pids": sorted(steam_pids),
        }

    def _scan_steam_proxy_connections(self) -> Dict[str, Any]:
        if platform.system().lower() != "linux":
            return {"observed": False, "source": ""}

        commands = [
            ["ss", "-tnpH"],
            ["ss", "-tnp"],
        ]
        observed_lines: List[str] = []

        for cmd in commands:
            try:
                result = subprocess.run(
                    cmd,
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=8,
                    env=self._system_cmd_env(),
                )
            except Exception:
                continue
            if result.returncode != 0:
                continue
            for raw in (result.stdout or "").splitlines():
                line = raw.strip()
                if not line:
                    continue
                if "127.0.0.1" not in line:
                    continue
                if f":{self.socks_port}" not in line and f":{self.http_port}" not in line:
                    continue
                if not re.search(r"steam(webhelper)?", line, flags=re.IGNORECASE):
                    continue
                observed_lines.append(line)
            if observed_lines:
                break

        return {
            "observed": bool(observed_lines),
            "source": "\n".join(observed_lines[:4]),
        }

    def _discover_steam_proxy_state(self, force: bool = False) -> Dict[str, Any]:
        now = time.time()
        if (
            not force
            and self.cached_steam_proxy_state
            and self.cached_steam_checked_at
            and (now - self.cached_steam_checked_at) < self.steam_cache_ttl_seconds
        ):
            state = dict(self.cached_steam_proxy_state)
        else:
            file_state = self._scan_steam_proxy_files()
            process_state = self._scan_steam_process_proxy_state()
            socket_state = self._scan_steam_proxy_connections()

            source_parts = []
            if file_state.get("source"):
                source_parts.append(f"config: {file_state['source']}")
            if process_state.get("source"):
                source_parts.append(f"process: {process_state['source']}")
            if socket_state.get("source"):
                source_parts.append(f"socket: {socket_state['source']}")
            if self.steam_client_available:
                source_parts.append(
                    "steamclient: "
                    f"mode={self.steam_client_proxy_mode} "
                    f"address={self.steam_client_proxy_address or '-'} "
                    f"port={self.steam_client_proxy_port}"
                )

            configured = bool(
                self.steam_client_proxy_applied
                or file_state.get("configured")
                or process_state.get("configured")
            )
            observed = bool(socket_state.get("observed"))
            error: Optional[str] = None
            if not configured and not observed:
                error = self.steam_client_proxy_error or "Steam/Game Mode proxy path is not detected"
            elif configured and not observed and not self.steam_client_proxy_applied:
                error = "Steam/Game Mode proxy is configured but traffic through it is not observed"

            state = {
                "configured": configured,
                "observed": observed,
                "source": " | ".join(source_parts),
                "error": error,
                "checkedAt": now,
                "steamClientAvailable": self.steam_client_available,
                "steamClientProxyApplied": self.steam_client_proxy_applied,
                "steamClientProxyMode": self.steam_client_proxy_mode,
                "steamClientProxyAddress": self.steam_client_proxy_address,
                "steamClientProxyPort": self.steam_client_proxy_port,
                "steamClientProxyError": self.steam_client_proxy_error,
            }
            self.cached_steam_proxy_state = dict(state)
            self.cached_steam_checked_at = now

        self.steam_proxy_configured = bool(state.get("configured"))
        self.steam_proxy_observed = bool(state.get("observed"))
        self.steam_proxy_source = str(state.get("source", "") or "")
        self.steam_proxy_error = state.get("error")
        self.steam_proxy_checked_at = float(state.get("checkedAt", now) or now)
        return state

    async def _wait_proxy_ready(self, timeout_seconds: float = 3.5) -> Dict[str, Any]:
        deadline = time.time() + max(0.5, timeout_seconds)
        last = self._runtime_probe()
        while time.time() < deadline:
            if last.get("ok"):
                return last
            await asyncio.sleep(0.25)
            last = self._runtime_probe()
        return last

    async def _start_proxy_with_retries(self, profile_id: Optional[str], retries: int = 2) -> Dict[str, Any]:
        total_attempts = max(1, int(retries) + 1)
        last_result: Dict[str, Any] = {"ok": False, "status": "Error", "error": "Unknown start error"}

        for attempt in range(1, total_attempts + 1):
            result = await self.start_proxy(profile_id)
            if result.get("ok"):
                probe = await self._wait_proxy_ready(timeout_seconds=3.5)
                if probe.get("ok"):
                    result["attempt"] = attempt
                    result["restarted"] = attempt > 1
                    return result

                last_result = {
                    "ok": False,
                    "status": "Error",
                    "error": probe.get("error") or "Proxy listeners are not ready",
                }
                self._set_error(str(last_result["error"]))
                await self.stop_proxy()
            else:
                last_result = result

            if attempt < total_attempts:
                self._append_log(f"[proxy] auto-reconnect attempt {attempt + 1}/{total_attempts}")
                await asyncio.sleep(0.8)

        return last_result

    def _detect_system_proxy(self) -> bool:
        try:
            if self.env_proxy_path.exists():
                content = self.env_proxy_path.read_text(encoding="utf-8", errors="ignore")
                has_socks = f"socks5h://{self.socks_host}:{self.socks_port}" in content
                has_http = f"http://{self.socks_host}:{self.http_port}" in content
                if has_socks or has_http:
                    return True

            if self.kioslaverc_path.exists():
                text = self.kioslaverc_path.read_text(encoding="utf-8", errors="ignore")
                has_proxy_type = re.search(r"^\s*ProxyType\s*=\s*1\s*$", text, flags=re.MULTILINE) is not None
                has_socks = (
                    re.search(
                        rf"^\s*socksProxy\s*=\s*{re.escape(self.socks_host)}\s+{self.socks_port}\s*$",
                        text,
                        flags=re.MULTILINE,
                    )
                    is not None
                )
                has_http = (
                    re.search(
                        rf"^\s*httpProxy\s*=\s*{re.escape(self.socks_host)}\s+{self.http_port}\s*$",
                        text,
                        flags=re.MULTILINE,
                    )
                    is not None
                )
                has_https = (
                    re.search(
                        rf"^\s*httpsProxy\s*=\s*{re.escape(self.socks_host)}\s+{self.http_port}\s*$",
                        text,
                        flags=re.MULTILINE,
                    )
                    is not None
                )
                if has_proxy_type and (has_socks or has_http or has_https):
                    return True
        except Exception:
            pass
        return False

    def _rewrite_proxy_settings_section(self, updates: Dict[str, str]):
        section_name = "Proxy Settings"
        section_re = re.compile(r"^\s*\[([^\]]+)\]\s*$")
        key_re = re.compile(r"^\s*([^=]+?)\s*=")

        if self.kioslaverc_path.exists():
            original = self.kioslaverc_path.read_text(encoding="utf-8", errors="ignore")
        else:
            original = ""

        lines = original.splitlines(keepends=True)
        out: List[str] = []
        in_target = False
        target_found = False
        touched: set[str] = set()

        def flush_missing():
            for key, value in updates.items():
                if key not in touched:
                    out.append(f"{key}={value}\n")

        for line in lines:
            section_match = section_re.match(line)
            if section_match:
                if in_target:
                    flush_missing()
                    touched.clear()
                current = section_match.group(1).strip()
                in_target = current == section_name
                target_found = target_found or in_target
                out.append(line if line.endswith("\n") else line + "\n")
                continue

            if in_target:
                key_match = key_re.match(line)
                if key_match:
                    key = key_match.group(1).strip()
                    if key in updates:
                        if key not in touched:
                            out.append(f"{key}={updates[key]}\n")
                            touched.add(key)
                        continue
                out.append(line if line.endswith("\n") else line + "\n")
            else:
                out.append(line if line.endswith("\n") else line + "\n")

        if in_target:
            flush_missing()
            touched.clear()

        if not target_found:
            if out and out[-1].strip():
                out.append("\n")
            out.append(f"[{section_name}]\n")
            for key, value in updates.items():
                out.append(f"{key}={value}\n")

        self.kioslaverc_path.parent.mkdir(parents=True, exist_ok=True)
        self.kioslaverc_path.write_text("".join(out), encoding="utf-8")

    def _signal_proxy_reload(self):
        # Try both qdbus (Plasma 5) and qdbus6 (Plasma 6 / SteamOS 4) for compatibility.
        qdbus_commands = [
            ["qdbus6", "org.kde.KIO.Scheduler", "/KIO/Scheduler", "reparseConfiguration"],
            ["qdbus", "org.kde.KIO.Scheduler", "/KIO/Scheduler", "reparseConfiguration"],
        ]
        dbus_send_commands = [
            # Plasma 5 signal
            [
                "dbus-send",
                "--session",
                "--type=signal",
                "/KIO/Scheduler",
                "org.kde.KIO.Scheduler.reparseSlaveConfiguration",
                "string:",
            ],
            # Plasma 6 signal (new path)
            [
                "dbus-send",
                "--session",
                "--type=signal",
                "/KIO/Scheduler",
                "org.kde.KIO.Scheduler.reparseConfiguration",
            ],
        ]
        all_commands = qdbus_commands + dbus_send_commands
        env = self._system_cmd_env()
        # Ensure we run on the correct user DBus session bus.
        # Decky may run in a detached context without DBUS_SESSION_BUS_ADDRESS.
        if "DBUS_SESSION_BUS_ADDRESS" not in env:
            uid = os.getuid()
            candidate = f"/run/user/{uid}/bus"
            if os.path.exists(candidate):
                env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={candidate}"
        for cmd in all_commands:
            try:
                result = subprocess.run(
                    cmd,
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=4,
                    env=env,
                )
                if result.returncode == 0:
                    self._append_log(f"[dbus] OK: {cmd[0]}")
                else:
                    err = (result.stderr or "").strip()
                    if err:
                        self._append_log(f"[dbus] {cmd[0]} failed: {err}")
            except FileNotFoundError:
                self._append_log(f"[dbus] {cmd[0]} not found, skipping")
            except Exception as e:
                self._append_log(f"[dbus] {cmd[0]} error: {e}")

    def _refresh_steam_network_session(self) -> List[str]:
        actions: List[str] = []

        # Re-read KDE proxy config for UI/network stack.
        # NOTE: Do NOT kill or restart steamwebhelper — on Steam Deck this causes
        # a full session reset or device reboot. D-Bus signals are sufficient to
        # notify the KDE/Qt network layer about proxy changes.
        self._signal_proxy_reload()
        actions.append("KDE proxy reload signaled")

        return actions

    def _guard_script_content(self) -> str:
        template = """#!/usr/bin/env python3
import os
import re
import socket
import subprocess
from pathlib import Path

HOST = "__HOST__"
SOCKS_PORT = __SOCKS_PORT__
HTTP_PORT = __HTTP_PORT__

home_dir = Path(os.environ.get("HOME", str(Path.home())))
env_proxy_path = home_dir / ".config" / "environment.d" / "90-black-lollipop-proxy.conf"
kioslaverc_path = home_dir / ".config" / "kioslaverc"


def detect_stale_proxy() -> bool:
    try:
        if env_proxy_path.exists():
            content = env_proxy_path.read_text(encoding="utf-8", errors="ignore")
            has_socks = f"socks5h://{HOST}:{SOCKS_PORT}" in content
            has_http = f"http://{HOST}:{HTTP_PORT}" in content
            if has_socks or has_http:
                return True

        if kioslaverc_path.exists():
            text = kioslaverc_path.read_text(encoding="utf-8", errors="ignore")
            has_proxy_type = re.search(r"^\\s*ProxyType\\s*=\\s*1\\s*$", text, flags=re.MULTILINE) is not None
            has_socks = re.search(
                rf"^\\s*socksProxy\\s*=\\s*{re.escape(HOST)}\\s+{SOCKS_PORT}\\s*$",
                text,
                flags=re.MULTILINE,
            ) is not None
            has_http = re.search(
                rf"^\\s*httpProxy\\s*=\\s*{re.escape(HOST)}\\s+{HTTP_PORT}\\s*$",
                text,
                flags=re.MULTILINE,
            ) is not None
            has_https = re.search(
                rf"^\\s*httpsProxy\\s*=\\s*{re.escape(HOST)}\\s+{HTTP_PORT}\\s*$",
                text,
                flags=re.MULTILINE,
            ) is not None
            if has_proxy_type and (has_socks or has_http or has_https):
                return True
    except Exception:
        pass
    return False


def local_listener_alive(port: int) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.35)
    try:
        sock.connect((HOST, int(port)))
        return True
    except Exception:
        return False
    finally:
        try:
            sock.close()
        except Exception:
            pass


def rewrite_proxy_settings_off() -> None:
    section_name = "Proxy Settings"
    updates = {
        "ProxyType": "0",
        "NoProxyFor": "localhost,127.0.0.1",
        "httpProxy": "",
        "httpsProxy": "",
        "ftpProxy": "",
        "socksProxy": "",
        "ReversedException": "false",
    }
    section_re = re.compile(r"^\\s*\\[([^\\]]+)\\]\\s*$")
    key_re = re.compile(r"^\\s*([^=]+?)\\s*=")

    if kioslaverc_path.exists():
        original = kioslaverc_path.read_text(encoding="utf-8", errors="ignore")
    else:
        original = ""

    lines = original.splitlines(keepends=True)
    out = []
    in_target = False
    target_found = False
    touched = set()

    def flush_missing():
        for key, value in updates.items():
            if key not in touched:
                out.append(f"{key}={value}\\n")

    for line in lines:
        section_match = section_re.match(line)
        if section_match:
            if in_target:
                flush_missing()
                touched.clear()
            current = section_match.group(1).strip()
            in_target = current == section_name
            target_found = target_found or in_target
            out.append(line if line.endswith("\\n") else line + "\\n")
            continue

        if in_target:
            key_match = key_re.match(line)
            if key_match:
                key = key_match.group(1).strip()
                if key in updates:
                    if key not in touched:
                        out.append(f"{key}={updates[key]}\\n")
                        touched.add(key)
                    continue
            out.append(line if line.endswith("\\n") else line + "\\n")
        else:
            out.append(line if line.endswith("\\n") else line + "\\n")

    if in_target:
        flush_missing()
        touched.clear()

    if not target_found:
        if out and out[-1].strip():
            out.append("\\n")
        out.append(f"[{section_name}]\\n")
        for key, value in updates.items():
            out.append(f"{key}={value}\\n")

    kioslaverc_path.parent.mkdir(parents=True, exist_ok=True)
    kioslaverc_path.write_text("".join(out), encoding="utf-8")


def signal_proxy_reload() -> None:
    commands = [
        ["qdbus", "org.kde.KIO.Scheduler", "/KIO/Scheduler", "reparseConfiguration"],
        [
            "dbus-send",
            "--session",
            "--type=signal",
            "/KIO/Scheduler",
            "org.kde.KIO.Scheduler.reparseSlaveConfiguration",
            "string:",
        ],
    ]
    for cmd in commands:
        try:
            subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4)
        except Exception:
            pass


def clear_stale_proxy() -> None:
    try:
        env_proxy_path.unlink(missing_ok=True)
    except Exception:
        pass

    try:
        rewrite_proxy_settings_off()
    except Exception:
        pass

    signal_proxy_reload()


if __name__ == "__main__":
    if detect_stale_proxy():
        if not (local_listener_alive(SOCKS_PORT) or local_listener_alive(HTTP_PORT)):
            clear_stale_proxy()
"""
        return (
            template.replace("__HOST__", self.socks_host)
            .replace("__SOCKS_PORT__", str(self.socks_port))
            .replace("__HTTP_PORT__", str(self.http_port))
        )

    def _ensure_network_guard(self):
        try:
            self.guard_script_path.parent.mkdir(parents=True, exist_ok=True)
            script_content = self._guard_script_content()
            if (
                not self.guard_script_path.exists()
                or self.guard_script_path.read_text(encoding="utf-8", errors="ignore") != script_content
            ):
                self.guard_script_path.write_text(script_content, encoding="utf-8")
            self.guard_script_path.chmod(0o755)

            service_content = (
                "[Unit]\n"
                "Description=Truffle Proxy stale network guard\n\n"
                "[Service]\n"
                "Type=oneshot\n"
                f"ExecStart=/usr/bin/python3 {self.guard_script_path}\n"
            )
            timer_content = (
                "[Unit]\n"
                "Description=Truffle Proxy stale network guard timer\n\n"
                "[Timer]\n"
                "OnBootSec=1min\n"
                "OnUnitActiveSec=1min\n\n"
                "[Install]\n"
                "WantedBy=timers.target\n"
            )
            self.guard_service_path.parent.mkdir(parents=True, exist_ok=True)
            if (
                not self.guard_service_path.exists()
                or self.guard_service_path.read_text(encoding="utf-8", errors="ignore") != service_content
            ):
                self.guard_service_path.write_text(service_content, encoding="utf-8")
            if (
                not self.guard_timer_path.exists()
                or self.guard_timer_path.read_text(encoding="utf-8", errors="ignore") != timer_content
            ):
                self.guard_timer_path.write_text(timer_content, encoding="utf-8")

            # Run once immediately and register in user systemd for next boots.
            subprocess.run(
                ["python3", str(self.guard_script_path)],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
                env=self._system_cmd_env(),
            )
            for cmd in (
                ["systemctl", "--user", "daemon-reload"],
                ["systemctl", "--user", "enable", self.guard_timer_name],
                ["systemctl", "--user", "start", self.guard_timer_name],
            ):
                try:
                    subprocess.run(
                        cmd,
                        check=False,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=8,
                        env=self._system_cmd_env(),
                    )
                except Exception:
                    pass
        except Exception as e:
            self._append_log(f"[guard] install warning: {e}")

    def _apply_system_proxy(self):
        # 1) Session/user environment proxies for many CLI apps and services.
        self.env_proxy_path.parent.mkdir(parents=True, exist_ok=True)
        socks_url = f"socks5h://{self.socks_host}:{self.socks_port}"
        http_url = f"http://{self.socks_host}:{self.http_port}"
        self.env_proxy_path.write_text(
            "\n".join(
                [
                    f"ALL_PROXY={socks_url}",
                    f"all_proxy={socks_url}",
                    f"HTTP_PROXY={http_url}",
                    f"http_proxy={http_url}",
                    f"HTTPS_PROXY={http_url}",
                    f"https_proxy={http_url}",
                    "NO_PROXY=localhost,127.0.0.1",
                    "no_proxy=localhost,127.0.0.1",
                    "",
                ]
            ),
            encoding="utf-8",
        )

        # 2) KDE proxy settings for UI/browser components.
        if self.kioslaverc_path.exists():
            if not self.kioslaverc_backup_path.exists():
                self.kioslaverc_backup_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(self.kioslaverc_path, self.kioslaverc_backup_path)

        self._rewrite_proxy_settings_section(
            {
                "ProxyType": "1",
                "NoProxyFor": "localhost,127.0.0.1",
                "httpProxy": f"{self.socks_host} {self.http_port}",
                "httpsProxy": f"{self.socks_host} {self.http_port}",
                "ftpProxy": f"{self.socks_host} {self.http_port}",
                "socksProxy": f"{self.socks_host} {self.socks_port}",
                "ReversedException": "false",
            }
        )

        self._signal_proxy_reload()
        self._sync_desktop_proxy_state(True, None)

    def _clear_system_proxy(self):
        try:
            self.env_proxy_path.unlink(missing_ok=True)
        except Exception:
            pass

        try:
            if self.kioslaverc_backup_path.exists():
                self.kioslaverc_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(self.kioslaverc_backup_path, self.kioslaverc_path)
                self.kioslaverc_backup_path.unlink(missing_ok=True)
            else:
                self._rewrite_proxy_settings_section(
                    {
                        "ProxyType": "0",
                        "NoProxyFor": "localhost,127.0.0.1",
                        "httpProxy": "",
                        "httpsProxy": "",
                        "ftpProxy": "",
                        "socksProxy": "",
                        "ReversedException": "false",
                    }
                )
        except Exception:
            pass

        self._signal_proxy_reload()
        self._sync_desktop_proxy_state(False, None)

    async def _main(self):
        self._start_auto_disable_watchdog()
        self._stop_grace_process_if_any()
        self._ensure_network_guard()
        self._run_startup_smart_fix_if_needed()
        try:
            if self.start_off_after_reboot and self.enabled:
                self._append_log("[proxy] startup: forced OFF by setting start_off_after_reboot")
                off_result = await self.set_enabled(False)
                if not off_result.get("ok"):
                    self._append_log(f"[proxy] startup forced OFF failed: {off_result.get('error')}")
                    # Extra fallback: at least clear global proxy files.
                    self._clear_system_proxy()
                self._sync_desktop_proxy_state(self._detect_system_proxy())
                self._discover_steam_proxy_state(force=True)
                self._clear_connection_status()
                return

            detected_proxy = self._detect_system_proxy()
            self._sync_desktop_proxy_state(detected_proxy)

            # Restore previous ON state after reboot/Steam restart.
            if self.enabled:
                self._append_log("[proxy] startup: restoring enabled state")
                start_result = await self._start_proxy_with_retries(self.active_profile_id, retries=2)
                if not start_result.get("ok"):
                    self._append_log(f"[proxy] startup restore failed: {start_result.get('error')}")
                    self.enabled = False
                    self._save_state()
                    if not self._is_running():
                        try:
                            self._clear_system_proxy()
                            self._refresh_steam_network_session()
                        except Exception as clear_err:
                            self._append_log(f"[proxy] startup restore clear warning: {clear_err}")
                    return

                try:
                    try:
                        self._clear_system_proxy()
                    except Exception as clear_err:
                        self._append_log(f"[proxy] startup pre-apply clear warning: {clear_err}")
                    self.last_apply_attempt_at = time.time()
                    self.last_apply_error = None
                    self._apply_system_proxy()
                    try:
                        self._refresh_steam_network_session()
                    except Exception as refresh_err:
                        self._append_log(f"[proxy] startup steam refresh warning: {refresh_err}")
                    self._sync_desktop_proxy_state(self._detect_system_proxy())
                    if not self.desktop_proxy_applied:
                        self.desktop_proxy_error = "Desktop proxy helper check failed after startup"
                        self.system_proxy_error = self.desktop_proxy_error
                    self._discover_steam_proxy_state(force=True)
                    await self._probe_proxy_connectivity()
                except Exception as e:
                    self._append_log(f"[proxy] startup apply system proxy warning: {e}")
                    self.last_apply_error = str(e)
                    self._sync_desktop_proxy_state(False, str(e))
                return

            # OFF state: ensure stale global proxy does not remain after reboot.
            if detected_proxy and not self._is_running():
                self._append_log("[proxy] startup: detected stale proxy settings, clearing")
                self._clear_system_proxy()
            self._discover_steam_proxy_state(force=True)
            self._clear_connection_status()
            # Safety net: short-lived direct local listener to prevent temporary
            # Steam cached-proxy internet loss right after startup/install.
            if not self.enabled and not self._is_running():
                self._start_uninstall_grace_proxy(seconds=180)
        except Exception as e:
            self._append_log(f"[proxy] startup cleanup warning: {e}")
        return

    async def _unload(self):
        await self._stop_auto_disable_watchdog()
        had_proxy_state = self._is_running() or self.system_proxy_applied
        await self.stop_proxy()
        if had_proxy_state:
            # Keep temporary direct local listener to avoid internet drop
            # while Steam refreshes proxy state after plugin removal.
            self._start_uninstall_grace_proxy(seconds=600)

    def _save_profiles(self):
        payload = {
            "profiles": self.profiles,
            "activeProfileId": self.active_profile_id,
        }
        with self.profiles_path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

    def _save_state(self):
        payload = {
            "enabled": bool(self.enabled),
            "steamDownloadsDirect": bool(self.steam_downloads_direct),
            "autoDisableAfter60m": bool(self.auto_disable_after_60m),
            "startOffAfterReboot": bool(self.start_off_after_reboot),
            "uiLanguage": str(self.ui_language),
            "startupSmartFixStateVersion": int(self.startup_smart_fix_state_version),
        }
        with self.state_path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

    def _load_state(self):
        if not self.state_path.exists():
            self.enabled = False
            self._save_state()
            return

        try:
            with self.state_path.open("r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                self.enabled = bool(raw.get("enabled", False))
                self.steam_downloads_direct = bool(raw.get("steamDownloadsDirect", False))
                self.auto_disable_after_60m = bool(raw.get("autoDisableAfter60m", False))
                self.start_off_after_reboot = bool(raw.get("startOffAfterReboot", False))
                raw_lang = str(raw.get("uiLanguage", "ru")).strip().lower()
                self.ui_language = raw_lang if raw_lang in {"ru", "en", "zh"} else "ru"
                self.startup_smart_fix_state_version = int(raw.get("startupSmartFixStateVersion", 0) or 0)
            else:
                self.enabled = False
                self.steam_downloads_direct = False
                self.auto_disable_after_60m = False
                self.start_off_after_reboot = False
                self.ui_language = "ru"
                self.startup_smart_fix_state_version = 0
        except Exception:
            self.enabled = False
            self.steam_downloads_direct = False
            self.auto_disable_after_60m = False
            self.start_off_after_reboot = False
            self.ui_language = "ru"
            self.startup_smart_fix_state_version = 0
            self._save_state()

    def _run_startup_smart_fix_if_needed(self):
        if self.startup_smart_fix_state_version >= self.startup_smart_fix_version:
            return

        try:
            # Soft strategy: apply fix only if we are OFF and stale global proxy
            # settings are still detected.
            if not self.enabled and not self._is_running() and self._detect_system_proxy():
                self._append_log("[startup-fix] stale proxy detected on first run after update; applying smart fix")
                self._clear_system_proxy()
                try:
                    self._refresh_steam_network_session()
                except Exception as refresh_err:
                    self._append_log(f"[startup-fix] steam refresh warning: {refresh_err}")
                self.startup_notice = "Сеть автоматически восстановлена. Перезагрузи Steam Deck 1 раз."
            self._sync_desktop_proxy_state(self._detect_system_proxy())
            self._discover_steam_proxy_state(force=True)
        except Exception as e:
            self._append_log(f"[startup-fix] warning: {e}")
        finally:
            self.startup_smart_fix_state_version = self.startup_smart_fix_version
            self._save_state()

    def _load_profiles(self):
        if not self.profiles_path.exists():
            self._save_profiles()
            return

        try:
            with self.profiles_path.open("r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                self.profiles = raw.get("profiles", [])
                self.active_profile_id = raw.get("activeProfileId")
            elif isinstance(raw, list):
                self.profiles = raw
                self.active_profile_id = None
            else:
                self.profiles = []
                self.active_profile_id = None
        except Exception:
            self.profiles = []
            self.active_profile_id = None
            self._save_profiles()

    def _extract_vless_uri(self, text: str) -> str:
        source = (text or "").strip()
        if not source:
            raise ValueError("Empty VLESS input")

        trailing_chars = ".,;!?)]}>\"'`»“”‘’"
        for match in re.finditer(r"vless://[^\s<>'\"`]+", source, flags=re.IGNORECASE):
            candidate = match.group(0).strip().strip("'\"`“”‘’")
            while candidate and candidate[-1] in trailing_chars:
                candidate = candidate[:-1]
            if candidate.lower().startswith("vless://"):
                return candidate

        raise ValueError("No vless:// URI found")

    def _safe_extract_vless_uri(self, text: str) -> str:
        try:
            return self._extract_vless_uri(text)
        except Exception:
            return ""

    def _decode_backup_payload(self, backup: str) -> Dict[str, Any]:
        raw = (backup or "").strip()
        if not raw:
            raise ValueError("Empty backup payload")

        if raw.startswith("{"):
            decoded_text = raw
        else:
            candidates = re.findall(r"[A-Za-z0-9_\-+/=]{40,}", raw)
            token = max(candidates, key=len) if candidates else raw
            padding = "=" * ((4 - len(token) % 4) % 4)
            try:
                decoded_text = base64.urlsafe_b64decode((token + padding).encode("utf-8")).decode("utf-8")
            except Exception:
                decoded_text = base64.b64decode((token + padding).encode("utf-8")).decode("utf-8")

        payload = json.loads(decoded_text)
        if not isinstance(payload, dict):
            raise ValueError("Backup format is invalid")
        return payload

    def _parse_vless_uri(self, uri: str) -> Dict[str, Any]:
        clean_uri = self._extract_vless_uri(uri)
        parsed = urlparse(clean_uri)

        if parsed.scheme.lower() != "vless":
            raise ValueError("URI must start with vless://")
        if not parsed.username:
            raise ValueError("Missing UUID")
        if not parsed.hostname:
            raise ValueError("Missing host")
        if not parsed.port:
            raise ValueError("Missing port")

        query = parse_qs(parsed.query)

        def q(name: str, default: str = "") -> str:
            return query.get(name, [default])[0]

        security = q("security")
        transport = (q("type", "tcp") or "tcp").lower()

        if security.lower() != "reality":
            raise ValueError("Only security=reality is supported")
        if transport not in ("tcp", "xhttp", "splithttp"):
            raise ValueError("Only type=tcp, xhttp or splithttp is supported")

        profile = {
            "id": str(uuid.uuid4()),
            "name": unquote(parsed.fragment) if parsed.fragment else "New Profile",
            "uri": clean_uri,
            "uuid": parsed.username,
            "host": parsed.hostname,
            "port": parsed.port,
            "security": security,
            "sni": q("sni"),
            "fp": q("fp"),
            "pbk": q("pbk"),
            "sid": q("sid"),
            "flow": q("flow"),
            "type": transport,
            "path": unquote(q("path", q("spx", "/"))) or "/",
            "hostHeader": q("host"),
            "createdAt": int(time.time()),
        }

        missing = [k for k in ["sni", "fp", "pbk", "sid"] if not profile[k]]
        if missing:
            raise ValueError(f"Missing query params: {', '.join(missing)}")

        return profile

    def _build_xray_config(self, profile: Dict[str, Any], force_splithttp: bool = False) -> Dict[str, Any]:
        profile_type = str(profile.get("type", "tcp")).lower()
        if profile_type not in ("tcp", "xhttp", "splithttp"):
            profile_type = "tcp"

        transport_type = profile_type
        if force_splithttp and profile_type in ("xhttp", "splithttp"):
            transport_type = "splithttp"

        stream_settings: Dict[str, Any] = {
            "network": transport_type,
            "security": "reality",
            "realitySettings": {
                "show": False,
                "serverName": profile["sni"],
                "fingerprint": profile["fp"],
                "publicKey": profile["pbk"],
                "shortId": profile["sid"],
            },
        }

        if transport_type in ("xhttp", "splithttp"):
            transport_settings_key = "splithttpSettings" if transport_type == "splithttp" else "xhttpSettings"
            transport_settings: Dict[str, Any] = {"path": profile["path"]}

            # Optional explicit Host from URI query (if provided by the user profile).
            # Do not force host=sni because many xhttp profiles work only with path.
            host_header = str(profile.get("hostHeader", "")).strip()
            if host_header:
                transport_settings["host"] = host_header
            stream_settings[transport_settings_key] = transport_settings

        user_flow = str(profile.get("flow", "")) if transport_type == "tcp" else ""

        direct_domains: List[str] = []
        if self.play_count_bypass_enabled:
            direct_domains.extend(self.play_count_bypass_domains)
        if self.steam_downloads_direct:
            direct_domains.extend(self.steam_download_bypass_domains)

        # Preserve order and remove duplicates.
        seen: set[str] = set()
        unique_direct_domains: List[str] = []
        for domain in direct_domains:
            if domain not in seen:
                seen.add(domain)
                unique_direct_domains.append(domain)

        routing_rules: List[Dict[str, Any]] = []
        if unique_direct_domains:
            routing_rules.append(
                {
                    "type": "field",
                    "domain": unique_direct_domains,
                    "outboundTag": "direct",
                }
            )
        routing_rules.append(
            {
                "type": "field",
                "inboundTag": ["socks-in", "http-in"],
                "outboundTag": "proxy",
            }
        )

        return {
            "log": {"loglevel": "warning"},
            "inbounds": [
                {
                    "tag": "socks-in",
                    "listen": self.socks_host,
                    "port": self.socks_port,
                    "protocol": "socks",
                    "settings": {"auth": "noauth", "udp": True},
                },
                {
                    "tag": "http-in",
                    "listen": self.socks_host,
                    "port": self.http_port,
                    "protocol": "http",
                    "settings": {},
                },
            ],
            "outbounds": [
                {
                    "tag": "proxy",
                    "protocol": "vless",
                    "settings": {
                        "vnext": [
                            {
                                "address": profile["host"],
                                "port": profile["port"],
                                "users": [
                                    {
                                        "id": profile["uuid"],
                                        "encryption": "none",
                                        "flow": user_flow,
                                    }
                                ],
                            }
                        ]
                    },
                    "streamSettings": stream_settings,
                },
                {
                    "tag": "direct",
                    "protocol": "freedom",
                    "settings": {},
                },
            ],
            "routing": {"domainStrategy": "AsIs", "rules": routing_rules},
        }

    def _build_direct_config(self) -> Dict[str, Any]:
        return {
            "log": {"loglevel": "warning"},
            "inbounds": [
                {
                    "tag": "socks-in",
                    "listen": self.socks_host,
                    "port": self.socks_port,
                    "protocol": "socks",
                    "settings": {"auth": "noauth", "udp": True},
                },
                {
                    "tag": "http-in",
                    "listen": self.socks_host,
                    "port": self.http_port,
                    "protocol": "http",
                    "settings": {},
                },
            ],
            "outbounds": [
                {
                    "tag": "direct",
                    "protocol": "freedom",
                    "settings": {},
                }
            ],
            "routing": {
                "domainStrategy": "AsIs",
                "rules": [
                    {
                        "type": "field",
                        "inboundTag": ["socks-in", "http-in"],
                        "outboundTag": "direct",
                    }
                ],
            },
        }

    def _terminate_process_locked(self):
        if not self.process:
            return
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=3)
        self.process = None
        self.runtime_mode = "stopped"
        self._reset_traffic_baseline()
        self._clear_connection_status()

    def _stop_grace_process_if_any(self):
        if not self.grace_pid_path.exists():
            return
        try:
            pid_text = self.grace_pid_path.read_text(encoding="utf-8", errors="ignore").strip()
            pid = int(pid_text)
            try:
                os.kill(pid, 15)
            except ProcessLookupError:
                pass
            except Exception:
                pass
        except Exception:
            pass
        finally:
            self.grace_pid_path.unlink(missing_ok=True)

    def _start_uninstall_grace_proxy(self, seconds: int = 600):
        if platform.system().lower() != "linux":
            return
        try:
            self._ensure_xray(None)
            self._stop_grace_process_if_any()

            config = self._build_direct_config()
            with self.grace_config_path.open("w", encoding="utf-8") as f:
                json.dump(config, f, indent=2)

            proc = subprocess.Popen(
                [
                    "timeout",
                    str(max(30, int(seconds))),
                    str(self.xray_bin),
                    "run",
                    "-c",
                    str(self.grace_config_path),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=self._system_cmd_env(),
                start_new_session=True,
            )
            self.grace_pid_path.write_text(str(proc.pid), encoding="utf-8")
            self._append_log(f"[proxy] started uninstall grace proxy pid={proc.pid} for {seconds}s")
        except Exception as e:
            self._append_log(f"[proxy] uninstall grace proxy failed: {e}")

    def _launch_xray_with_config_locked(self, config: Dict[str, Any]):
        with self.config_path.open("w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)

        self.log_buffer.clear()
        self.process = subprocess.Popen(
            [str(self.xray_bin), "run", "-c", str(self.config_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            env=self._system_cmd_env(),
        )
        self._start_log_thread()

    def _is_running(self) -> bool:
        return bool(self.process and self.process.poll() is None)

    def _refresh_runtime_state(self):
        if self.status in ("Running", "Starting") and not self._is_running():
            self.status = "Stopped"
        if not self._is_running() and self.runtime_mode != "stopped":
            self.runtime_mode = "stopped"
            self.connected_since = None
        if not self.enabled or not self._is_running() or self.runtime_mode != "proxy":
            self._clear_connection_status()

    def _consume_auto_disabled_reason(self) -> Optional[str]:
        reason = self.auto_disabled_reason
        self.auto_disabled_reason = None
        return reason

    def _consume_startup_notice(self) -> Optional[str]:
        notice = self.startup_notice
        self.startup_notice = None
        return notice

    def _start_auto_disable_watchdog(self):
        if self.auto_disable_task is None or self.auto_disable_task.done():
            self.auto_disable_task = asyncio.create_task(self._auto_disable_watchdog())

    async def _stop_auto_disable_watchdog(self):
        task, self.auto_disable_task = self.auto_disable_task, None
        if task is None:
            return
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    async def _auto_disable_watchdog(self):
        # Runs in the backend so the timer works while the plugin panel is closed.
        while True:
            await asyncio.sleep(self.auto_disable_check_interval)
            try:
                await self._apply_auto_disable_if_needed()
            except Exception as e:
                self._append_log(f"[guard] auto-disable warning: {e}")

    async def _apply_auto_disable_if_needed(self):
        if self.action_lock.locked():
            # A user action is in progress; re-evaluate on the next tick.
            return
        if not self.auto_disable_after_60m or not self.enabled:
            self.auto_disable_deadline = None
            return
        if not self._is_running() or self.runtime_mode != "proxy":
            return
        now = time.time()
        if self.auto_disable_deadline is None:
            self.auto_disable_deadline = now + 3600
            return
        if now < self.auto_disable_deadline:
            return

        self._append_log("[guard] auto-disable: 60 minutes reached, stopping proxy")
        # Same path as a manual OFF: Xray stays up in direct mode, because Steam keeps
        # using the local proxy port until the frontend clears its setting.
        result = await self.set_enabled(False)
        self.auto_disabled_reason = "Автовыключение: прошло 60 минут, прокси выключен."
        if not result.get("ok"):
            self._append_log(f"[guard] auto-disable direct mode failed: {result.get('error')}")
            self._start_uninstall_grace_proxy(seconds=420)

    def _set_error(self, msg: str):
        self.error = msg
        self.status = "Error"

    def _clear_error(self):
        self.error = None

    def _resolve_profile(self, profile_id: Optional[str] = None) -> Dict[str, Any]:
        target = profile_id or self.active_profile_id
        if not target:
            raise ValueError("No active profile selected")

        profile = next((p for p in self.profiles if p.get("id") == target), None)
        if not profile:
            raise ValueError("Profile not found")
        return profile

    def _append_log(self, line: str):
        clean = line.rstrip("\n")
        if clean:
            self.log_buffer.append(clean)

    def _start_log_thread(self):
        if not self.process or not self.process.stdout:
            return

        def _reader(proc: subprocess.Popen):
            try:
                for line in proc.stdout:
                    self._append_log(line)
            except Exception as e:
                self._append_log(f"[log-reader-error] {e}")

        self.log_thread = threading.Thread(target=_reader, args=(self.process,), daemon=True)
        self.log_thread.start()

    def _get_xray_asset_name(self) -> str:
        system = platform.system().lower()
        machine = platform.machine().lower()

        if system != "linux":
            raise RuntimeError(f"Unsupported OS for auto-install: {platform.system()}")

        if machine in ("x86_64", "amd64"):
            return "Xray-linux-64.zip"
        if machine in ("aarch64", "arm64"):
            return "Xray-linux-arm64-v8a.zip"

        raise RuntimeError(f"Unsupported architecture: {platform.machine()}")

    def _read_xray_version(self, binary: Path) -> Optional[tuple]:
        try:
            result = subprocess.run(
                [str(binary), "version"],
                check=False,
                capture_output=True,
                text=True,
                timeout=8,
                env=self._system_cmd_env(),
            )
            out = (result.stdout or "") + "\n" + (result.stderr or "")
            match = re.search(r"Xray\s+(\d+)\.(\d+)\.(\d+)", out, flags=re.IGNORECASE)
            if not match:
                return None
            return (int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except Exception:
            return None

    def _profile_security_and_transport(self, profile: Optional[Dict[str, Any]]) -> tuple[str, str]:
        if not profile:
            return "", ""

        security = str(profile.get("security", "")).lower()
        transport = str(profile.get("type", "")).lower()

        # Backward compatibility: if old stored profile misses fields, parse from URI.
        if (not security or not transport) and profile.get("uri"):
            try:
                parsed = urlparse(str(profile.get("uri")))
                q = parse_qs(parsed.query or "")
                if not security:
                    security = str(q.get("security", [""])[0]).lower()
                if not transport:
                    transport = str(q.get("type", [""])[0]).lower()
            except Exception:
                pass

        return security, transport

    def _requires_modern_xray(self, profile: Optional[Dict[str, Any]]) -> bool:
        security, transport = self._profile_security_and_transport(profile)
        return security == "reality" and transport in ("xhttp", "splithttp")

    def _is_xray_compatible(self, binary: Path, profile: Optional[Dict[str, Any]]) -> bool:
        if not binary.exists() or not binary.is_file():
            return False
        if binary.stat().st_size <= 100_000:
            return False

        version = self._read_xray_version(binary)
        if version is None:
            return False
        if version < self.required_xray_version:
            return False
        if not self._requires_modern_xray(profile):
            return True
        # XHTTP+REALITY compatibility is expected on modern 25.x+ cores.
        return version >= (25, 0, 0)

    def _download_xray(self):
        asset = self._get_xray_asset_name()
        url = f"https://github.com/XTLS/Xray-core/releases/download/v{self.xray_version}/{asset}"

        tmp_dir = self.data_dir / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        archive_path = tmp_dir / asset

        self._append_log(f"[xray] Downloading {url}")
        downloaded = False
        errors: List[str] = []

        def _record_error(prefix: str, value: str):
            text = f"{prefix}: {value}".strip()
            errors.append(text)
            self._append_log(f"[xray] {text}")

        # Attempt 1: Python urllib (normal certificate verification)
        try:
            with urlopen(url, timeout=30) as response, archive_path.open("wb") as out:
                shutil.copyfileobj(response, out)
            downloaded = True
        except Exception as e:
            _record_error("urllib failed", str(e))

        # Attempt 1b: Python urllib with unverified SSL context (fallback for broken cert chain)
        if not downloaded:
            try:
                with urlopen(url, timeout=30, context=ssl._create_unverified_context()) as response, archive_path.open("wb") as out:
                    shutil.copyfileobj(response, out)
                downloaded = True
                self._append_log("[xray] Downloaded with unverified SSL fallback")
            except Exception as e:
                _record_error("urllib(unverified) failed", str(e))

        # Attempt 2: curl with normal verification
        if not downloaded:
            try:
                result = subprocess.run(
                    [
                        "curl",
                        "-L",
                        "--fail",
                        "--retry",
                        "3",
                        "--connect-timeout",
                        "20",
                        "-o",
                        str(archive_path),
                        url,
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=180,
                    env=self._system_cmd_env(),
                )
                if result.returncode == 0 and archive_path.exists() and archive_path.stat().st_size > 0:
                    downloaded = True
                else:
                    err = (result.stderr or "").strip() or (result.stdout or "").strip()
                    _record_error("curl failed", err or "unknown error")
            except Exception as e:
                _record_error("curl unavailable", str(e))

        # Attempt 3: curl -k only for broken certificate environments
        if not downloaded:
            ssl_msg = " | ".join(errors)
            if "CERTIFICATE_VERIFY_FAILED" in ssl_msg or "certificate verify failed" in ssl_msg:
                self._append_log("[xray] TLS verification failed, trying insecure curl -k fallback")
            try:
                result = subprocess.run(
                    [
                        "curl",
                        "-k",
                        "-L",
                        "--fail",
                        "--retry",
                        "3",
                        "--connect-timeout",
                        "20",
                        "-o",
                        str(archive_path),
                        url,
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=180,
                    env=self._system_cmd_env(),
                )
                if result.returncode == 0 and archive_path.exists() and archive_path.stat().st_size > 0:
                    downloaded = True
                else:
                    err = (result.stderr or "").strip() or (result.stdout or "").strip()
                    _record_error("curl -k failed", err or "unknown error")
            except Exception as e:
                _record_error("curl -k unavailable", str(e))

        # Attempt 4: wget without certificate verification
        if not downloaded:
            try:
                result = subprocess.run(
                    [
                        "wget",
                        "--no-check-certificate",
                        "-O",
                        str(archive_path),
                        url,
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=180,
                    env=self._system_cmd_env(),
                )
                if result.returncode == 0 and archive_path.exists() and archive_path.stat().st_size > 0:
                    downloaded = True
                else:
                    err = (result.stderr or "").strip() or (result.stdout or "").strip()
                    _record_error("wget failed", err or "unknown error")
            except Exception as e:
                _record_error("wget unavailable", str(e))

        if not downloaded:
            preview = "; ".join(errors[-3:]) if errors else "all download methods failed"
            raise RuntimeError(f"Cannot download Xray archive: {preview}")

        with ZipFile(archive_path) as zf:
            members = [m for m in zf.namelist() if Path(m).name == "xray" and not m.endswith("/")]
            if not members:
                raise RuntimeError("Xray archive does not contain xray binary")
            extracted_path = Path(zf.extract(members[0], path=tmp_dir))

        self.xray_bin.parent.mkdir(parents=True, exist_ok=True)
        if self.xray_bin.exists():
            self.xray_bin.unlink()
        shutil.move(str(extracted_path), str(self.xray_bin))

        mode = self.xray_bin.stat().st_mode
        self.xray_bin.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        self._append_log(f"[xray] Installed at {self.xray_bin}")

        try:
            archive_path.unlink(missing_ok=True)
        except Exception:
            pass

    def _copy_xray_from_known_locations(self, profile: Optional[Dict[str, Any]] = None) -> bool:
        home = Path(os.environ.get("HOME", str(Path.home())))
        plugins_dir = home / "homebrew" / "plugins"
        candidates: List[Path] = []

        # 1) bundled binary in this plugin folder
        candidates.append(self.bundled_xray_bin)

        # 2) binaries from other Decky plugins (TunnelDeck/SD Helper/etc.)
        if plugins_dir.exists():
            for plugin_dir in plugins_dir.iterdir():
                candidates.append(plugin_dir / "bin" / "xray")

        seen: set[str] = set()
        for candidate in candidates:
            try:
                key = str(candidate.resolve()) if candidate.exists() else str(candidate)
            except Exception:
                key = str(candidate)
            if key in seen:
                continue
            seen.add(key)

            try:
                if not self._is_xray_compatible(candidate, profile):
                    continue

                self.xray_bin.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(candidate, self.xray_bin)
                mode = self.xray_bin.stat().st_mode
                self.xray_bin.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
                self._append_log(f"[xray] Reused existing binary from {candidate}")
                return True
            except Exception as e:
                self._append_log(f"[xray] Skip candidate {candidate}: {e}")

        return False

    def _ensure_xray(self, profile: Optional[Dict[str, Any]] = None):
        if self._is_xray_compatible(self.xray_bin, profile):
            return
        if self._copy_xray_from_known_locations(profile):
            return
        self._download_xray()
        if not self._is_xray_compatible(self.xray_bin, profile):
            raise RuntimeError(
                "Installed Xray is too old for this profile (needs modern core for REALITY + XHTTP/SplitHTTP)"
            )

    async def list_profiles(self):
        self._refresh_runtime_state()
        if not self.enabled and not self._is_running() and self._detect_system_proxy():
            self._append_log("[proxy] state-check: stale global proxy detected, clearing")
            self._clear_system_proxy()
        self._sync_desktop_proxy_state(self._detect_system_proxy())
        self._discover_steam_proxy_state(force=False)
        self._refresh_connection_state(force_steam=False)
        traffic_rx, traffic_tx = self._get_traffic_delta()
        uptime_seconds = self._get_uptime_seconds()
        wifi_ssid = self._get_cached_wifi_ssid()
        auto_disabled_reason = self._consume_auto_disabled_reason()
        startup_notice = self._consume_startup_notice()
        return {
            "ok": True,
            "profiles": self.profiles,
            "activeProfileId": self.active_profile_id,
            "status": self.status,
            "error": self.error,
            "enabled": self.enabled,
            "pid": self.process.pid if self._is_running() else None,
            "trafficRxBytes": traffic_rx,
            "trafficTxBytes": traffic_tx,
            "uptimeSeconds": uptime_seconds,
            "socksReady": self._is_running() and self.runtime_mode == "proxy",
            "httpReady": self._is_running() and self.runtime_mode == "proxy",
            "wifiSsid": wifi_ssid,
            "steamDownloadsDirect": self.steam_downloads_direct,
            "playCountBypassEnabled": self.play_count_bypass_enabled,
            "autoDisableAfter60m": self.auto_disable_after_60m,
            "startOffAfterReboot": self.start_off_after_reboot,
            "autoDisabledReason": auto_disabled_reason,
            "startupNotice": startup_notice,
            "uiLanguage": self.ui_language,
            "lastApplyAttemptAt": self.last_apply_attempt_at or None,
            "lastApplyError": self.last_apply_error,
            **self._steam_proxy_payload(),
            **self._connection_payload(),
        }

    async def get_proxy_status(self):
        # Unlike get_state, does not consume one-shot notices meant for the panel.
        self._refresh_runtime_state()
        return {"ok": True, "enabled": self.enabled, "status": self.status}

    async def get_state(self):
        self._refresh_runtime_state()
        if not self.enabled and not self._is_running() and self._detect_system_proxy():
            self._append_log("[proxy] state-check: stale global proxy detected, clearing")
            self._clear_system_proxy()
        self._sync_desktop_proxy_state(self._detect_system_proxy())
        self._discover_steam_proxy_state(force=False)
        self._refresh_connection_state(force_steam=False)
        traffic_rx, traffic_tx = self._get_traffic_delta()
        uptime_seconds = self._get_uptime_seconds()
        wifi_ssid = self._get_cached_wifi_ssid()
        auto_disabled_reason = self._consume_auto_disabled_reason()
        startup_notice = self._consume_startup_notice()
        return {
            "ok": True,
            "status": self.status,
            "error": self.error,
            "enabled": self.enabled,
            "pid": self.process.pid if self._is_running() else None,
            "activeProfileId": self.active_profile_id,
            "trafficRxBytes": traffic_rx,
            "trafficTxBytes": traffic_tx,
            "uptimeSeconds": uptime_seconds,
            "socksReady": self._is_running() and self.runtime_mode == "proxy",
            "httpReady": self._is_running() and self.runtime_mode == "proxy",
            "wifiSsid": wifi_ssid,
            "steamDownloadsDirect": self.steam_downloads_direct,
            "playCountBypassEnabled": self.play_count_bypass_enabled,
            "autoDisableAfter60m": self.auto_disable_after_60m,
            "startOffAfterReboot": self.start_off_after_reboot,
            "autoDisabledReason": auto_disabled_reason,
            "startupNotice": startup_notice,
            "uiLanguage": self.ui_language,
            "lastApplyAttemptAt": self.last_apply_attempt_at or None,
            "lastApplyError": self.last_apply_error,
            **self._steam_proxy_payload(),
            **self._connection_payload(),
        }

    async def add_profile(self, uri: str):
        try:
            profile = self._parse_vless_uri(uri)
            self.profiles.append(profile)
            if not self.active_profile_id:
                self.active_profile_id = profile["id"]
            self._save_profiles()
            self._clear_error()
            return {
                "ok": True,
                "profile": profile,
                "activeProfileId": self.active_profile_id,
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    async def delete_profile(self, profile_id: str):
        try:
            before = len(self.profiles)
            self.profiles = [p for p in self.profiles if p.get("id") != profile_id]

            if len(self.profiles) == before:
                raise ValueError("Profile not found")

            if self.active_profile_id == profile_id:
                self.active_profile_id = self.profiles[0]["id"] if self.profiles else None

            self._save_profiles()
            return {
                "ok": True,
                "activeProfileId": self.active_profile_id,
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    async def rename_profile(self, profile_id: str, name: str):
        try:
            new_name = (name or "").strip()
            if not new_name:
                raise ValueError("Profile name cannot be empty")

            profile = next((p for p in self.profiles if p.get("id") == profile_id), None)
            if not profile:
                raise ValueError("Profile not found")

            profile["name"] = new_name
            self._save_profiles()
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    async def set_active_profile(self, profile_id: str):
        try:
            if not any(p.get("id") == profile_id for p in self.profiles):
                raise ValueError("Profile not found")
            self.active_profile_id = profile_id
            self._save_profiles()
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    async def start_proxy(self, profile_id: Optional[str] = None):
        profile: Optional[Dict[str, Any]] = None
        with self.process_lock:
            self._stop_grace_process_if_any()
            if self._is_running():
                if self.runtime_mode == "proxy":
                    self.status = "Running"
                    if self.connected_since is None:
                        self.connected_since = time.time()
                    if self.traffic_base_rx is None or self.traffic_base_tx is None:
                        self._set_traffic_baseline()
                    return {
                        "ok": True,
                        "status": self.status,
                        "pid": self.process.pid,
                    }
                self._append_log("[xray] Switching from direct mode to proxy mode")
                self._terminate_process_locked()

            try:
                if profile_id:
                    self.active_profile_id = profile_id
                    self._save_profiles()

                profile = self._resolve_profile(profile_id)

                try:
                    self._ensure_xray(profile)
                except Exception as install_error:
                    raise RuntimeError(f"xray missing/incompatible and auto-install failed: {install_error}")

                version = self._read_xray_version(self.xray_bin)
                if version:
                    self._append_log(f"[xray] Using binary {self.xray_bin} version {version[0]}.{version[1]}.{version[2]}")
                else:
                    self._append_log(f"[xray] Using binary {self.xray_bin} (version unknown)")

                mode = self.xray_bin.stat().st_mode
                if not (mode & stat.S_IXUSR):
                    self.xray_bin.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

                config = self._build_xray_config(profile, force_splithttp=False)
                self.status = "Starting"
                self._clear_error()
                self._set_connection_checking()
                self._launch_xray_with_config_locked(config)
                self.runtime_mode = "proxy"

            except Exception as e:
                self._set_error(str(e))
                return {"ok": False, "status": self.status, "error": self.error}

        await asyncio.sleep(0.8)
        retry_with_splithttp = False
        with self.process_lock:
            if not self._is_running():
                output = "\n".join(self.log_buffer)[-1000:]
                if "unknown transport protocol: xhttp" in output.lower():
                    retry_with_splithttp = True
                    self._append_log("[xray] Detected old core, retrying with splithttp transport")
                    self.process = None
                    self.runtime_mode = "stopped"
                else:
                    self._set_error(f"Xray exited early. {output}".strip())
                    return {"ok": False, "status": self.status, "error": self.error}

            else:
                self.status = "Running"
                self.connected_since = time.time()
                if self.traffic_base_rx is None or self.traffic_base_tx is None:
                    self._set_traffic_baseline()
                self._set_connection_checking()
                return {
                    "ok": True,
                    "status": self.status,
                    "pid": self.process.pid,
                }

        if retry_with_splithttp:
            if not profile:
                return {"ok": False, "status": "Error", "error": "Profile not available for fallback"}

            with self.process_lock:
                try:
                    config = self._build_xray_config(profile, force_splithttp=True)
                    self.status = "Starting"
                    self._clear_error()
                    self._set_connection_checking()
                    self._launch_xray_with_config_locked(config)
                    self.runtime_mode = "proxy"
                except Exception as e:
                    self._set_error(str(e))
                    return {"ok": False, "status": self.status, "error": self.error}

            await asyncio.sleep(0.8)
            with self.process_lock:
                if not self._is_running():
                    output = "\n".join(self.log_buffer)[-1000:]
                    self._set_error(f"Xray exited early. {output}".strip())
                    return {"ok": False, "status": self.status, "error": self.error}

                self.status = "Running"
                self.connected_since = time.time()
                if self.traffic_base_rx is None or self.traffic_base_tx is None:
                    self._set_traffic_baseline()
                self._set_connection_checking()
                return {
                    "ok": True,
                    "status": self.status,
                    "pid": self.process.pid,
                }

        return {"ok": False, "status": "Error", "error": "Unexpected proxy start state"}

    async def start_xray(self, profile_id: Optional[str] = None):
        return await self.start_proxy(profile_id)

    async def start_direct_mode(self):
        with self.process_lock:
            try:
                self._stop_grace_process_if_any()
                # Reuse/ensure xray binary first.
                try:
                    self._ensure_xray(None)
                except Exception as ensure_error:
                    # Local dev (non-Linux) should not fail OFF flow because
                    # direct fallback is Steam Deck/Linux specific.
                    if platform.system().lower() != "linux":
                        self._append_log(f"[xray] direct fallback skipped on {platform.system()}: {ensure_error}")
                        self.runtime_mode = "stopped"
                        self.status = "Stopped"
                        self._clear_error()
                        self._clear_connection_status()
                        return {"ok": True, "status": self.status, "pid": None}
                    raise

                mode = self.xray_bin.stat().st_mode
                if not (mode & stat.S_IXUSR):
                    self.xray_bin.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

                if self._is_running() and self.runtime_mode == "direct":
                    self.status = "Stopped"
                    self._clear_error()
                    self._reset_traffic_baseline()
                    self._clear_connection_status()
                    return {"ok": True, "status": self.status, "pid": self.process.pid}

                if self._is_running():
                    self._append_log("[xray] Switching from proxy mode to direct fallback mode")
                    self._terminate_process_locked()

                config = self._build_direct_config()
                self._clear_error()
                self._launch_xray_with_config_locked(config)
                self.runtime_mode = "direct"
                self.status = "Stopped"
                self._reset_traffic_baseline()
                self._clear_connection_status()
            except Exception as e:
                self._set_error(str(e))
                return {"ok": False, "status": self.status, "error": self.error}

        await asyncio.sleep(0.6)
        with self.process_lock:
            if not self._is_running():
                output = "\n".join(self.log_buffer)[-1000:]
                self._set_error(f"Direct fallback exited early. {output}".strip())
                return {"ok": False, "status": self.status, "error": self.error}
            self.status = "Stopped"
            self._clear_connection_status()
            return {"ok": True, "status": self.status, "pid": self.process.pid}

    async def stop_proxy(self):
        with self.process_lock:
            if not self.process:
                self.status = "Stopped"
                self.runtime_mode = "stopped"
                self._clear_error()
                self._reset_traffic_baseline()
                self._clear_connection_status()
                try:
                    self._clear_system_proxy()
                except Exception as e:
                    self._append_log(f"[proxy] clear system proxy warning: {e}")
                return {"ok": True, "status": self.status}

            self._terminate_process_locked()
            self.status = "Stopped"
            self._clear_error()
            self._reset_traffic_baseline()
            self._clear_connection_status()
            try:
                self._clear_system_proxy()
            except Exception as e:
                self._append_log(f"[proxy] clear system proxy warning: {e}")
            return {"ok": True, "status": self.status}

    async def stop_xray(self):
        return await self.stop_proxy()

    def _self_heal_before_enable(self):
        try:
            self._stop_grace_process_if_any()
        except Exception:
            pass

        with self.process_lock:
            if self._is_running() and self.runtime_mode == "direct":
                self._append_log("[self-heal] stopping direct fallback before enable")
                self._terminate_process_locked()
                self.runtime_mode = "stopped"
                self.status = "Stopped"
                self._clear_error()
                self._reset_traffic_baseline()
                self._clear_connection_status()

        try:
            if self._detect_system_proxy() and not self._is_running():
                self._append_log("[self-heal] stale global proxy detected before enable, clearing")
                self._clear_system_proxy()
        except Exception as e:
            self._append_log(f"[self-heal] cleanup warning: {e}")

    async def set_enabled(self, enabled: bool, profile_id: Optional[str] = None):
        async with self.action_lock:
            if enabled:
                self._self_heal_before_enable()
                result = await self._start_proxy_with_retries(profile_id, retries=2)
                if result.get("ok"):
                    self.enabled = True
                    self.auto_disabled_reason = None
                    self._set_connection_checking()
                    if self.auto_disable_after_60m:
                        self.auto_disable_deadline = time.time() + 3600
                    else:
                        self.auto_disable_deadline = None
                    self._save_state()
                    try:
                        try:
                            self._clear_system_proxy()
                        except Exception as clear_err:
                            self._append_log(f"[proxy] pre-apply clear warning: {clear_err}")
                        self.last_apply_attempt_at = time.time()
                        self.last_apply_error = None
                        self._apply_system_proxy()
                        try:
                            self._refresh_steam_network_session()
                        except Exception as refresh_err:
                            self._append_log(f"[proxy] steam refresh warning after enable: {refresh_err}")
                        self._sync_desktop_proxy_state(self._detect_system_proxy())
                        if not self.desktop_proxy_applied:
                            self.desktop_proxy_error = "Desktop proxy helper check failed after enable"
                            self.system_proxy_error = self.desktop_proxy_error
                            result["warning"] = self.desktop_proxy_error
                        self._discover_steam_proxy_state(force=True)
                        probe_result = await self._probe_proxy_connectivity()
                        if not probe_result.get("ok"):
                            result["warning"] = probe_result.get("error", "Proxy route is not confirmed")
                    except Exception as e:
                        self._append_log(f"[proxy] apply system proxy warning: {e}")
                        self.last_apply_error = str(e)
                        self._sync_desktop_proxy_state(False, str(e))
                        result["warning"] = str(e)
                else:
                    self.enabled = False
                    self._clear_connection_status()
                    self._save_state()
                result["steamDownloadsDirect"] = self.steam_downloads_direct
                result["playCountBypassEnabled"] = self.play_count_bypass_enabled
                result["autoDisableAfter60m"] = self.auto_disable_after_60m
                result["startOffAfterReboot"] = self.start_off_after_reboot
                return {
                    **result,
                    "lastApplyAttemptAt": self.last_apply_attempt_at or None,
                    "lastApplyError": self.last_apply_error,
                    **self._steam_proxy_payload(),
                    **self._connection_payload(),
                }

            self.enabled = False
            self.auto_disabled_reason = None
            self.auto_disable_deadline = None
            self._clear_connection_status()
            self._save_state()
            try:
                self._clear_system_proxy()
                try:
                    self._refresh_steam_network_session()
                except Exception as refresh_err:
                    self._append_log(f"[proxy] steam refresh warning after disable: {refresh_err}")
            except Exception as e:
                self._append_log(f"[proxy] clear system proxy warning: {e}")
                self._sync_desktop_proxy_state(False, str(e))

            # Keep a local direct fallback listener so Steam does not lose internet
            # if it still has cached proxy settings for a while.
            result = await self.start_direct_mode()
            self._discover_steam_proxy_state(force=True)
            if not result.get("ok"):
                hard_stop = await self.stop_proxy()
                return {
                    "ok": False,
                    "status": hard_stop.get("status", "Stopped"),
                    "error": result.get("error", "Failed to switch to direct mode"),
                    "steamDownloadsDirect": self.steam_downloads_direct,
                    "playCountBypassEnabled": self.play_count_bypass_enabled,
                    "autoDisableAfter60m": self.auto_disable_after_60m,
                    "startOffAfterReboot": self.start_off_after_reboot,
                    "lastApplyAttemptAt": self.last_apply_attempt_at or None,
                    "lastApplyError": self.last_apply_error,
                    **self._steam_proxy_payload(),
                    **self._connection_payload(),
                }

            return {
                "ok": True,
                "status": "Stopped",
                "steamDownloadsDirect": self.steam_downloads_direct,
                "playCountBypassEnabled": self.play_count_bypass_enabled,
                "autoDisableAfter60m": self.auto_disable_after_60m,
                "startOffAfterReboot": self.start_off_after_reboot,
                "lastApplyAttemptAt": self.last_apply_attempt_at or None,
                "lastApplyError": self.last_apply_error,
                **self._steam_proxy_payload(),
                **self._connection_payload(),
            }

    async def _restart_proxy_after_settings_change(self) -> Dict[str, Any]:
        should_restart = False
        with self.process_lock:
            should_restart = self._is_running() and self.runtime_mode == "proxy"
            if should_restart:
                self._append_log("[proxy] restarting to apply routing settings")
                self._terminate_process_locked()

        if not should_restart:
            return {"ok": True, "status": self.status, "restarted": False}

        result = await self._start_proxy_with_retries(self.active_profile_id, retries=2)
        if result.get("ok"):
            if self.enabled:
                try:
                    self.last_apply_attempt_at = time.time()
                    self.last_apply_error = None
                    self._apply_system_proxy()
                    self._sync_desktop_proxy_state(self._detect_system_proxy())
                    self._discover_steam_proxy_state(force=True)
                    await self._probe_proxy_connectivity()
                except Exception as e:
                    self._append_log(f"[proxy] apply system proxy warning after restart: {e}")
                    self.last_apply_error = str(e)
                    self._sync_desktop_proxy_state(False, str(e))
            result["restarted"] = True
        return {
            **result,
            "lastApplyAttemptAt": self.last_apply_attempt_at or None,
            "lastApplyError": self.last_apply_error,
            **self._steam_proxy_payload(),
            **self._connection_payload(),
        }

    async def set_steam_downloads_direct(self, enabled: bool):
        try:
            next_value = bool(enabled)
            changed = self.steam_downloads_direct != next_value
            self.steam_downloads_direct = next_value
            self._save_state()

            restarted = False
            if changed and self.enabled:
                restart_result = await self._restart_proxy_after_settings_change()
                if not restart_result.get("ok"):
                    return {
                        "ok": False,
                        "error": restart_result.get("error", "Failed to apply Steam download routing"),
                        "steamDownloadsDirect": self.steam_downloads_direct,
                    }
                restarted = bool(restart_result.get("restarted"))

            return {
                "ok": True,
                "steamDownloadsDirect": self.steam_downloads_direct,
                "playCountBypassEnabled": self.play_count_bypass_enabled,
                "restarted": restarted,
                "status": self.status,
            }
        except Exception as e:
            return {"ok": False, "error": str(e), "steamDownloadsDirect": self.steam_downloads_direct}

    async def set_auto_disable_60m(self, enabled: bool):
        try:
            self.auto_disable_after_60m = bool(enabled)
            if self.auto_disable_after_60m and self.enabled and self._is_running() and self.runtime_mode == "proxy":
                self.auto_disable_deadline = time.time() + 3600
            else:
                self.auto_disable_deadline = None
            self._save_state()
            return {
                "ok": True,
                "autoDisableAfter60m": self.auto_disable_after_60m,
                "startOffAfterReboot": self.start_off_after_reboot,
            }
        except Exception as e:
            return {"ok": False, "error": str(e), "autoDisableAfter60m": self.auto_disable_after_60m}

    async def set_start_off_after_reboot(self, enabled: bool):
        try:
            self.start_off_after_reboot = bool(enabled)
            self._save_state()
            return {
                "ok": True,
                "autoDisableAfter60m": self.auto_disable_after_60m,
                "startOffAfterReboot": self.start_off_after_reboot,
            }
        except Exception as e:
            return {"ok": False, "error": str(e), "startOffAfterReboot": self.start_off_after_reboot}

    async def set_ui_language(self, language: str):
        try:
            candidate = str(language or "").strip().lower()
            if candidate not in {"ru", "en", "zh"}:
                raise ValueError("Unsupported language")
            self.ui_language = candidate
            self._save_state()
            return {"ok": True, "uiLanguage": self.ui_language}
        except Exception as e:
            return {"ok": False, "error": str(e), "uiLanguage": self.ui_language}

    async def sync_steam_proxy_state(self, state: Optional[Dict[str, Any]] = None):
        """Accept verified SteamClient proxy state from the frontend Steam context."""
        try:
            raw = state if isinstance(state, dict) else {}
            requested_enabled = bool(raw.get("requestedEnabled", False))
            available = bool(raw.get("available", False))
            reported_applied = bool(raw.get("applied", False))
            mode = self._safe_int(raw.get("proxyMode"))
            address = str(raw.get("address") or "")
            port = self._safe_int(raw.get("port"))
            reported_error = str(raw.get("error") or "").strip() or None

            proxy_matches = bool(
                available
                and reported_applied
                and mode == 2
                and address.lower() in {self.socks_host, "localhost"}
                and port == self.http_port
            )
            off_matches = bool(available and (mode == 0 or not address or not port))

            self.steam_client_available = available
            self.steam_client_proxy_mode = mode
            self.steam_client_proxy_address = address
            self.steam_client_proxy_port = port
            self.steam_client_proxy_checked_at = time.time()

            if requested_enabled:
                self.steam_client_proxy_applied = proxy_matches and reported_error is None
                self.steam_client_proxy_error = (
                    None
                    if self.steam_client_proxy_applied
                    else reported_error or "SteamClient did not confirm the local HTTP proxy"
                )
            else:
                self.steam_client_proxy_applied = False
                self.steam_client_proxy_error = (
                    None if off_matches and reported_error is None else reported_error or "SteamClient proxy did not turn off"
                )
                if self.steam_client_proxy_error is None:
                    self.steam_proxy_observed = False

            self.cached_steam_proxy_state = {}
            self.cached_steam_checked_at = 0.0
            self._discover_steam_proxy_state(force=True)
            self._refresh_connection_state(force_steam=False)

            ok = self.steam_client_proxy_applied if requested_enabled else self.steam_client_proxy_error is None
            return {
                "ok": ok,
                "error": self.steam_client_proxy_error,
                "status": self.status,
                "lastApplyAttemptAt": self.last_apply_attempt_at or None,
                "lastApplyError": self.last_apply_error,
                **self._steam_proxy_payload(),
                **self._connection_payload(),
            }
        except Exception as e:
            self.steam_client_proxy_applied = False
            self.steam_client_proxy_error = str(e)
            self.cached_steam_proxy_state = {}
            self.cached_steam_checked_at = 0.0
            self._discover_steam_proxy_state(force=True)
            return {
                "ok": False,
                "error": str(e),
                "status": self.status,
                **self._steam_proxy_payload(),
                **self._connection_payload(),
            }

    async def set_global_mode(self, enabled: bool):
        async with self.action_lock:
            try:
                if enabled:
                    self.last_apply_attempt_at = time.time()
                    self.last_apply_error = None
                    self._apply_system_proxy()
                    self._sync_desktop_proxy_state(self._detect_system_proxy())
                    self._discover_steam_proxy_state(force=True)
                    if self.enabled and self._is_running() and self.runtime_mode == "proxy":
                        await self._probe_proxy_connectivity()
                else:
                    self._clear_system_proxy()
                    self._discover_steam_proxy_state(force=True)
                    self._clear_connection_status()
                return {
                    "ok": True,
                    "steamDownloadsDirect": self.steam_downloads_direct,
                    "playCountBypassEnabled": self.play_count_bypass_enabled,
                    "lastApplyAttemptAt": self.last_apply_attempt_at or None,
                    "lastApplyError": self.last_apply_error,
                    **self._steam_proxy_payload(),
                    **self._connection_payload(),
                }
            except Exception as e:
                self.last_apply_error = str(e)
                self._sync_desktop_proxy_state(False, str(e))
                return {
                    "ok": False,
                    "error": str(e),
                    "steamDownloadsDirect": self.steam_downloads_direct,
                    "playCountBypassEnabled": self.play_count_bypass_enabled,
                    "lastApplyAttemptAt": self.last_apply_attempt_at or None,
                    "lastApplyError": self.last_apply_error,
                    **self._steam_proxy_payload(),
                    **self._connection_payload(),
                }

    async def export_profiles_backup(self):
        try:
            active_profile = next((p for p in self.profiles if p.get("id") == self.active_profile_id), None)
            payload = {
                "version": 1,
                "createdAt": int(time.time()),
                "activeProfileUri": active_profile.get("uri") if active_profile else "",
                "steamDownloadsDirect": self.steam_downloads_direct,
                "profiles": [
                    {
                        "name": p.get("name", ""),
                        "uri": p.get("uri", ""),
                    }
                    for p in self.profiles
                    if p.get("uri")
                ],
            }
            encoded = base64.urlsafe_b64encode(
                json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            ).decode("utf-8")
            return {"ok": True, "backup": encoded, "count": len(payload["profiles"])}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    async def import_profiles_backup(self, backup: str, merge: bool = False):
        try:
            payload = self._decode_backup_payload(backup)
            raw_profiles = payload.get("profiles")
            if not isinstance(raw_profiles, list) or not raw_profiles:
                raise ValueError("Backup has no profiles")

            imported_profiles: List[Dict[str, Any]] = []
            for raw_profile in raw_profiles:
                if not isinstance(raw_profile, dict):
                    continue
                uri = str(raw_profile.get("uri", "")).strip()
                if not uri:
                    continue
                parsed = self._parse_vless_uri(uri)
                name = str(raw_profile.get("name", "")).strip()
                if name:
                    parsed["name"] = name
                imported_profiles.append(parsed)

            if not imported_profiles:
                raise ValueError("No valid profiles in backup")

            if bool(merge):
                merged: Dict[str, Dict[str, Any]] = {}
                for profile in self.profiles:
                    clean_uri = self._safe_extract_vless_uri(str(profile.get("uri", "")))
                    key = clean_uri or str(uuid.uuid4())
                    merged[key] = profile
                for profile in imported_profiles:
                    clean_uri = self._safe_extract_vless_uri(str(profile.get("uri", "")))
                    key = clean_uri or str(uuid.uuid4())
                    merged[key] = profile
                self.profiles = list(merged.values())
            else:
                self.profiles = imported_profiles

            active_uri = self._safe_extract_vless_uri(str(payload.get("activeProfileUri", "")))
            if active_uri:
                selected = next(
                    (
                        profile
                        for profile in self.profiles
                        if self._safe_extract_vless_uri(str(profile.get("uri", ""))) == active_uri
                    ),
                    None,
                )
                self.active_profile_id = selected.get("id") if selected else (self.profiles[0].get("id") if self.profiles else None)
            else:
                self.active_profile_id = self.profiles[0].get("id") if self.profiles else None

            if isinstance(payload.get("steamDownloadsDirect"), bool):
                self.steam_downloads_direct = bool(payload.get("steamDownloadsDirect"))

            self._save_profiles()
            self._save_state()
            return {
                "ok": True,
                "count": len(self.profiles),
                "activeProfileId": self.active_profile_id,
                "steamDownloadsDirect": self.steam_downloads_direct,
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    async def decode_qr_image(self, image_data: str):
        if not image_data:
            return {"ok": False, "error": "Empty image payload"}

        try:
            payload = image_data.split(",", 1)[1] if "," in image_data else image_data
            raw = base64.b64decode(payload, validate=True)
        except Exception:
            return {"ok": False, "error": "Invalid image payload"}

        temp_path: Optional[Path] = None
        try:
            with NamedTemporaryFile(delete=False, suffix=".png") as tmp:
                tmp.write(raw)
                temp_path = Path(tmp.name)

            result = subprocess.run(
                ["zbarimg", "--quiet", "--raw", str(temp_path)],
                check=False,
                capture_output=True,
                text=True,
                timeout=12,
                env=self._system_cmd_env(),
            )

            out = (result.stdout or "").strip()
            if result.returncode != 0 or not out:
                err = (result.stderr or "").strip()
                return {"ok": False, "error": err or "Cannot decode QR from image"}

            uri = self._extract_vless_uri(out)
            return {"ok": True, "uri": uri}
        except FileNotFoundError:
            return {"ok": False, "error": "QR decoder not available on system"}
        except Exception as e:
            return {"ok": False, "error": str(e)}
        finally:
            if temp_path:
                temp_path.unlink(missing_ok=True)

    async def get_logs(self):
        return {"ok": True, "lines": list(self.log_buffer)}

    async def diagnose_network(self):
        self._refresh_runtime_state()
        probe = self._runtime_probe()
        steam_state = self._discover_steam_proxy_state(force=True)
        pid = self.process.pid if self._is_running() else None
        xray_version = self._read_xray_version(self.xray_bin) if self.xray_bin.exists() else None
        xray_version_text = (
            f"{xray_version[0]}.{xray_version[1]}.{xray_version[2]}"
            if xray_version
            else "unknown"
        )
        lines: List[str] = [
            f"Xray: {'running' if probe.get('running') else 'stopped'}",
            f"Xray version: {xray_version_text}",
            f"Required Xray version: {self.xray_version}",
            f"PID: {pid if pid is not None else '-'}",
            f"SOCKS {self.socks_port}: {'open' if probe.get('socksReady') else 'closed'}",
            f"HTTP {self.http_port}: {'open' if probe.get('httpReady') else 'closed'}",
            f"Desktop helper: {'On' if self.desktop_proxy_applied else 'Off'}",
            f"SteamClient API: {'Available' if self.steam_client_available else 'Unavailable'}",
            f"SteamClient proxy: {'Applied' if self.steam_client_proxy_applied else 'Off'}",
            (
                "SteamClient proxy info: "
                f"mode={self.steam_client_proxy_mode if self.steam_client_proxy_mode is not None else '-'} "
                f"address={self.steam_client_proxy_address or '-'} "
                f"port={self.steam_client_proxy_port if self.steam_client_proxy_port is not None else '-'}"
            ),
            f"Steam proxy configured: {'Yes' if steam_state.get('configured') else 'No'}",
            f"Steam proxy observed: {'Yes' if steam_state.get('observed') else 'No'}",
            f"Connection state: {self.connection_state}",
            f"Enabled flag: {'On' if self.enabled else 'Off'}",
            f"Play Count bypass: {'On' if self.play_count_bypass_enabled else 'Off'}",
            f"Steam downloads direct: {'On' if self.steam_downloads_direct else 'Off'}",
            f"Auto-disable 60m: {'On' if self.auto_disable_after_60m else 'Off'}",
            f"Start OFF after reboot: {'On' if self.start_off_after_reboot else 'Off'}",
            f"Status: {self.status}",
        ]
        if self.desktop_proxy_error:
            lines.append(f"Desktop helper error: {self.desktop_proxy_error}")
        if self.steam_client_proxy_error:
            lines.append(f"SteamClient proxy error: {self.steam_client_proxy_error}")
        if steam_state.get("source"):
            lines.append(f"Steam proxy source: {steam_state.get('source')}")
        if steam_state.get("error"):
            lines.append(f"Steam proxy error: {steam_state.get('error')}")
        if self.connection_checked_at:
            lines.append(f"Connection checked at: {int(self.connection_checked_at)}")
        if self.connection_ip:
            lines.append(f"Proxy IP: {self.connection_ip}")
        if self.connection_error:
            lines.append(f"Connection error: {self.connection_error}")
        if self.last_apply_attempt_at:
            lines.append(f"Last apply attempt: {int(self.last_apply_attempt_at)}")
        if self.last_apply_error:
            lines.append(f"Last apply error: {self.last_apply_error}")
        if self.error:
            lines.append(f"Error: {self.error}")
        if probe.get("error"):
            lines.append(f"Probe: {probe.get('error')}")

        return {
            "ok": True,
            "report": "\n".join(lines),
            "details": {
                "running": probe.get("running"),
                "pid": pid,
                "socksReady": probe.get("socksReady"),
                "httpReady": probe.get("httpReady"),
                "desktopProxyApplied": self.desktop_proxy_applied,
                "desktopProxyError": self.desktop_proxy_error,
                "steamClientAvailable": self.steam_client_available,
                "steamClientProxyApplied": self.steam_client_proxy_applied,
                "steamClientProxyMode": self.steam_client_proxy_mode,
                "steamClientProxyAddress": self.steam_client_proxy_address,
                "steamClientProxyPort": self.steam_client_proxy_port,
                "steamClientProxyError": self.steam_client_proxy_error,
                "steamProxyConfigured": steam_state.get("configured"),
                "steamProxyObserved": steam_state.get("observed"),
                "steamProxySource": steam_state.get("source"),
                "steamProxyError": steam_state.get("error"),
                "enabled": self.enabled,
                "playCountBypassEnabled": self.play_count_bypass_enabled,
                "steamDownloadsDirect": self.steam_downloads_direct,
                "autoDisableAfter60m": self.auto_disable_after_60m,
                "startOffAfterReboot": self.start_off_after_reboot,
                "status": self.status,
                "error": self.error,
                "probeError": probe.get("error"),
                "connectionState": self.connection_state,
                "connectionIp": self.connection_ip,
                "connectionError": self.connection_error,
                "connectionCheckedAt": self.connection_checked_at or None,
                "lastApplyAttemptAt": self.last_apply_attempt_at or None,
                "lastApplyError": self.last_apply_error,
            },
        }

    async def emergency_reset_network(self):
        if self.action_lock.locked():
            return {"ok": False, "error": "Another network action is in progress"}
        try:
            # Canonical OFF flow: clear global proxy + keep local direct fallback
            # so Steam does not lose connectivity while settings are reloaded.
            off_result = await self.set_enabled(False)
            if not off_result.get("ok"):
                self._append_log(f"[reset] set_enabled(False) failed: {off_result.get('error')}")
                # Fallback path: hard stop + one-time grace direct listener.
                await self.stop_proxy()
                self._start_uninstall_grace_proxy(seconds=300)

            # Extra cleanup pass to guarantee default proxy settings on disk.
            self.enabled = False
            self._save_state()
            self._clear_system_proxy()
            self._sync_desktop_proxy_state(self._detect_system_proxy())
            self._discover_steam_proxy_state(force=True)
            if self.desktop_proxy_applied:
                self.desktop_proxy_error = "Desktop helper settings are still detected after reset"
                self.system_proxy_error = self.desktop_proxy_error
            else:
                self.desktop_proxy_error = None
                self.system_proxy_error = None

            diag = await self.diagnose_network()
            return {
                "ok": True,
                "status": self.status,
                "report": diag.get("report", ""),
                "steamDownloadsDirect": self.steam_downloads_direct,
                "playCountBypassEnabled": self.play_count_bypass_enabled,
                "lastApplyAttemptAt": self.last_apply_attempt_at or None,
                "lastApplyError": self.last_apply_error,
                **self._steam_proxy_payload(),
            }
        except Exception as e:
            self._set_error(f"Emergency reset failed: {e}")
            return {
                "ok": False,
                "status": self.status,
                "error": str(e),
                "steamDownloadsDirect": self.steam_downloads_direct,
                "playCountBypassEnabled": self.play_count_bypass_enabled,
                "lastApplyAttemptAt": self.last_apply_attempt_at or None,
                "lastApplyError": self.last_apply_error,
                **self._steam_proxy_payload(),
            }

    async def refresh_steam_network(self):
        async with self.action_lock:
            try:
                if self.enabled and self._is_running():
                    # Re-apply only the desktop helper, then rediscover Steam-owned state.
                    self.last_apply_attempt_at = time.time()
                    self.last_apply_error = None
                    self._apply_system_proxy()
                    self._sync_desktop_proxy_state(self._detect_system_proxy())

                actions = self._refresh_steam_network_session()
                self._discover_steam_proxy_state(force=True)
                if self.enabled and self._is_running() and self.runtime_mode == "proxy":
                    await self._probe_proxy_connectivity()
                diag = await self.diagnose_network()
                lines = ["Steam/Game Mode state rediscovery completed"] + actions
                if diag.get("report"):
                    lines.append("")
                    lines.append(diag.get("report", ""))

                return {
                    "ok": True,
                    "status": self.status,
                    "report": "\n".join(lines).strip(),
                    "steamDownloadsDirect": self.steam_downloads_direct,
                    "playCountBypassEnabled": self.play_count_bypass_enabled,
                    "lastApplyAttemptAt": self.last_apply_attempt_at or None,
                    "lastApplyError": self.last_apply_error,
                    **self._steam_proxy_payload(),
                    **self._connection_payload(),
                }
            except Exception as e:
                return {"ok": False, "error": str(e)}

    async def read_clipboard_text(self):
        commands = [
            ["wl-paste", "-n"],
            ["wl-paste", "--no-newline"],
            ["wl-paste", "--primary", "--no-newline"],
            ["xclip", "-selection", "clipboard", "-o"],
            ["xsel", "--clipboard", "--output"],
            ["qdbus", "org.kde.klipper", "/klipper", "org.kde.klipper.klipper.getClipboardContents"],
            ["qdbus6", "org.kde.klipper", "/klipper", "org.kde.klipper.klipper.getClipboardContents"],
            ["pbpaste"],
        ]

        errors: List[str] = []
        for cmd in commands:
            try:
                result = subprocess.run(
                    cmd,
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=6,
                    env=self._system_cmd_env(),
                )
                text = (result.stdout or "").strip()
                if result.returncode == 0 and text:
                    return {"ok": True, "text": text}
                err = (result.stderr or "").strip()
                if err:
                    errors.append(f"{cmd[0]}: {err}")
            except Exception as e:
                errors.append(f"{cmd[0]}: {e}")

        message = "Clipboard is unavailable"
        if errors:
            message = f"{message} ({'; '.join(errors[-2:])})"
        return {"ok": False, "error": message}

    def _probe_external_ip(self, check_mode: str) -> tuple[Optional[str], str]:
        def _parse_ip(output: str) -> Optional[str]:
            value = (output or "").strip()
            if re.match(r"^[0-9a-fA-F:.]+$", value):
                return value
            return None

        urls = [
            "https://api64.ipify.org",
            "https://api.ipify.org",
        ]

        errors: List[str] = []
        for url in urls:
            base_cmd = [
                "curl",
                "--silent",
                "--show-error",
                "--max-time",
                "6",
            ]
            if check_mode == "socks":
                base_cmd.extend(["--socks5-hostname", f"{self.socks_host}:{self.socks_port}"])
            elif check_mode == "http":
                base_cmd.extend(["--proxy", f"http://{self.socks_host}:{self.http_port}"])

            retry_variants = [base_cmd + [url]]
            if url.startswith("https://"):
                retry_variants.append(base_cmd + ["-k", url])

            for cmd in retry_variants:
                try:
                    result = subprocess.run(
                        cmd,
                        check=False,
                        capture_output=True,
                        text=True,
                        timeout=8,
                        env=self._system_cmd_env(),
                    )
                except Exception as e:
                    errors.append(f"{url}: {e}")
                    continue

                ip_value = _parse_ip(result.stdout or "")
                if result.returncode == 0 and ip_value:
                    return ip_value, ""

                stderr = (result.stderr or "").strip() or "invalid response"
                errors.append(f"{url}: {stderr}")

        return None, "; ".join(errors[-4:])

    async def _probe_proxy_connectivity(self):
        async with self.proxy_probe_lock:
            if self.enabled and self._is_running() and self.runtime_mode == "proxy":
                self._set_connection_checking()
            else:
                self._clear_connection_status()

            try:
                if self._is_running() and self.runtime_mode == "proxy":
                    socks_ip, socks_err = self._probe_external_ip("socks")
                    if not socks_ip:
                        result = {
                            "ok": False,
                            "mode": "proxy",
                            "error": f"SOCKS check failed: {socks_err or 'invalid response'}",
                        }
                        self._set_connection_from_probe(result)
                        return result

                    http_ip, http_err = self._probe_external_ip("http")
                    if not http_ip:
                        result = {
                            "ok": False,
                            "mode": "proxy",
                            "error": f"HTTP check failed: {http_err or 'invalid response'}",
                        }
                        self._set_connection_from_probe(result)
                        return result

                    if socks_ip != http_ip:
                        self._append_log(f"[proxy] SOCKS IP {socks_ip} differs from HTTP IP {http_ip}")

                    result = {"ok": True, "mode": "proxy", "ip": http_ip}
                    self._set_connection_from_probe(result)
                    return result

                direct_ip, direct_err = self._probe_external_ip("direct")
                if not direct_ip:
                    result = {
                        "ok": False,
                        "mode": "direct",
                        "error": f"Direct check failed: {direct_err or 'invalid response'}",
                    }
                    self._set_connection_from_probe(result)
                    return result
                result = {"ok": True, "mode": "direct", "ip": direct_ip}
                self._set_connection_from_probe(result)
                return result
            except FileNotFoundError:
                result = {"ok": False, "error": "curl is not available on system"}
                self._set_connection_from_probe(result)
                return result
            except Exception as e:
                result = {"ok": False, "error": str(e)}
                self._set_connection_from_probe(result)
                return result

    async def test_proxy(self):
        result = await self._probe_proxy_connectivity()
        if self.enabled and self._is_running() and self.runtime_mode == "proxy":
            if result.get("ok") and (self.steam_client_proxy_applied or self.steam_proxy_observed):
                result["message"] = (
                    f"Трафик идёт через локальный proxy: {result.get('ip')}"
                    if result.get("ip")
                    else "Трафик идёт через локальный proxy"
                )
            elif result.get("ok") and self.steam_proxy_configured:
                result["ok"] = False
                result["error"] = "Локальный proxy работает, но трафик Steam/Game Mode через него пока не наблюдается"
            elif result.get("ok"):
                result["ok"] = False
                result["error"] = "Локальный proxy работает, но Steam/Game Mode proxy не применён"
        else:
            if result.get("ok"):
                result["message"] = (
                    f"Трафик идёт напрямую: {result.get('ip')}"
                    if result.get("ip")
                    else "Трафик идёт напрямую"
                )
        return {
            **result,
            **self._steam_proxy_payload(),
            **self._connection_payload(),
        }
