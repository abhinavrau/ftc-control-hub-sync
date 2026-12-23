"""FakeHub: a Control Hub stand-in for tests (see the testing strategy doc).

It owns a temp folder that plays the Hub's /sdcard, writes wrapper scripts for
the fake adb and fake Wi-Fi tools, and runs a TCP listener that plays the Hub's
port 8080. The fake tools run as separate processes, so they talk to FakeHub
through control.json; a watcher thread opens or closes the listener to match.
"""
from __future__ import annotations

import json
import os
import select
import socket
import stat
import sys
import threading
import time
from pathlib import Path

FAKES = Path(__file__).resolve().parent / "fakes"
WIFI_TOOLS = ("netsh", "networksetup", "nmcli", "ipconfig")
FAKE_SERIAL = "fakehub00000001"  # the fake adb answers getprop ro.serialno with this too
HUB_WIFI_PASSWORD = "hub-wifi-secret-1234"  # in rcInfo.json, like the real Hub; must never be saved


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _write_wrapper(path_no_ext: Path, state: Path, script: Path, extra_args: list[str]) -> Path:
    py = sys.executable
    if os.name == "nt":
        path = path_no_ext.with_suffix(".cmd")
        args = " ".join(f'"{a}"' for a in extra_args)
        path.write_text(
            "@echo off\r\n"
            f'set "FAKE_HUB_STATE={state}"\r\n'
            f'"{py}" "{script}" {args} %*\r\n',
            encoding="utf-8")
    else:
        path = path_no_ext
        args = " ".join(f"'{a}'" for a in extra_args)
        path.write_text(
            "#!/bin/sh\n"
            f"FAKE_HUB_STATE='{state}'\nexport FAKE_HUB_STATE\n"
            f"exec '{py}' '{script}' {args} \"$@\"\n",
            encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


class FakeHub:
    def __init__(self, root: Path, hub_ssid: str = "FTC-TEST-RC"):
        self.root = root
        self.state = root / "hubstate"
        self.sdcard = self.state / "sdcard"
        self.bin = root / "fakebin"
        for d in (self.sdcard / "FIRST" / "blocks",
                  self.sdcard / "FIRST" / "java" / "src" / "org" / "firstinspires" / "ftc" / "teamcode",
                  self.bin):
            d.mkdir(parents=True, exist_ok=True)
        self.hub_ssid = hub_ssid
        # Files the Hub's web server hands out (Blocks editor files, /hardware).
        # Empty until a test fills it; without it, port 8080 only accepts and closes.
        self.web = root / "hubweb"
        self.http_log: list[str] = []
        self.port = _free_port()
        self.adb_path = str(_write_wrapper(self.bin / "adb", self.state, FAKES / "adb.py", []))
        for tool in WIFI_TOOLS:
            _write_wrapper(self.bin / tool, self.state, FAKES / "wifi.py", [tool])
        self._ctrl_lock = threading.Lock()
        self._sock_lock = threading.Lock()
        self._write({"hub_up": True, "hub_ssid": hub_ssid})
        self._sock: socket.socket | None = None
        self._accept_thread: threading.Thread | None = None
        self._listening = False
        self._stop = threading.Event()
        self._reconcile()
        self._watcher = threading.Thread(target=self._watch, daemon=True)
        self._watcher.start()

    # ---- control file ---------------------------------------------------

    def _read(self) -> dict:
        for _ in range(100):
            try:
                return json.loads((self.state / "control.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                time.sleep(0.01)
        return {}

    def _write(self, ctrl: dict) -> None:
        tmp = self.state / "control.json.tmp-hub"
        tmp.write_text(json.dumps(ctrl), encoding="utf-8")
        for _ in range(100):
            try:
                os.replace(tmp, self.state / "control.json")
                return
            except PermissionError:
                time.sleep(0.01)
        os.replace(tmp, self.state / "control.json")

    def set(self, **kw) -> None:
        with self._ctrl_lock:
            ctrl = self._read()
            ctrl.update(kw)
            if "fail_push_nth" in kw:
                ctrl["push_count"] = 0
            self._write(ctrl)
        self._reconcile()

    def control(self) -> dict:
        return self._read()

    def up(self) -> None:
        self.set(hub_up=True)

    def down(self) -> None:
        self.set(hub_up=False)

    # ---- port 8080 listener ---------------------------------------------

    def _reconcile(self) -> None:
        with self._sock_lock:
            want = bool(self._read().get("hub_up"))
            if want and not self._listening:
                self._open()
            elif not want and self._listening:
                self._close()

    def _watch(self) -> None:
        while not self._stop.wait(0.01):
            try:
                self._reconcile()
            except OSError:
                pass

    def _open(self) -> None:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", self.port))
        s.listen(16)
        self._sock = s
        self._listening = True
        t = threading.Thread(target=self._accept_loop, args=(s,), daemon=True)
        self._accept_thread = t
        t.start()

    def _accept_loop(self, s: socket.socket) -> None:
        while self._listening and self._sock is s:
            try:
                r, _, _ = select.select([s], [], [], 0.05)
                if r:
                    conn, _ = s.accept()
                    threading.Thread(target=self._serve_http, args=(conn,), daemon=True).start()
            except OSError:
                return

    def _serve_http(self, conn: socket.socket) -> None:
        """Answer one HTTP GET from self.web, the way the Hub serves its Blocks editor files."""
        try:
            conn.settimeout(5)
            data = b""
            while b"\r\n\r\n" not in data and len(data) < 65536:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                data += chunk
            parts = data.split(b"\r\n", 1)[0].decode("latin-1").split(" ")
            path = parts[1].split("?", 1)[0].lstrip("/") if len(parts) > 1 else ""
            self.http_log.append(path)
            target = (self.web / path).resolve()
            if path == "js/rcInfo.json":  # like the real Hub's, Wi-Fi password and all
                ctrl = self._read()
                body, status = json.dumps({
                    "deviceName": ctrl.get("device_name", self.hub_ssid),
                    "networkName": ctrl.get("device_name", self.hub_ssid),
                    "serialNumber": ctrl.get("serial", FAKE_SERIAL),
                    "passphrase": HUB_WIFI_PASSWORD,
                }).encode(), "200 OK"
            elif path and target.is_file() and self.web.resolve() in target.parents:
                body, status = target.read_bytes(), "200 OK"
            else:
                body, status = b"not found", "404 Not Found"
            conn.sendall(f"HTTP/1.0 {status}\r\nContent-Length: {len(body)}\r\n"
                         "Connection: close\r\n\r\n".encode("latin-1") + body)
        except OSError:
            pass
        finally:
            conn.close()

    def _close(self) -> None:
        self._listening = False
        s, self._sock = self._sock, None
        if self._accept_thread:
            self._accept_thread.join(1)
        if s:
            s.close()

    def close(self) -> None:
        self._stop.set()
        self._watcher.join(1)
        with self._sock_lock:
            self._close()

    # ---- /sdcard helpers ------------------------------------------------

    def path(self, remote: str) -> Path:
        assert remote.startswith("/sdcard/")
        return self.sdcard / remote[len("/sdcard/"):]

    def put(self, remote: str, content: str | bytes) -> None:
        p = self.path(remote)
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, str):
            content = content.encode("utf-8")
        p.write_bytes(content)

    def read(self, remote: str) -> str:
        return self.path(remote).read_text(encoding="utf-8")

    def remove(self, remote: str) -> None:
        self.path(remote).unlink()

    def files(self, remote: str = "/sdcard/FIRST") -> list[str]:
        base = self.path(remote)
        return sorted(p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file())

    def snapshot(self) -> dict[str, bytes]:
        base = self.sdcard
        return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file()}

    # ---- logs -----------------------------------------------------------

    def _log(self, name: str) -> list[dict]:
        p = self.state / name
        if not p.exists():
            return []
        return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line]

    def wifi_log(self) -> list[dict]:
        return self._log("wifi.log")

    def adb_log(self) -> list[dict]:
        return self._log("adb.log")
