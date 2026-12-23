from __future__ import annotations

import http.client
import json
import subprocess
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import local_helper as lh  # noqa: E402
from fakehub import FakeHub  # noqa: E402

TOKEN = "t" * 32
TEAMCODE = "/sdcard/FIRST/java/src/org/firstinspires/ftc/teamcode"
# Where the fake Hub's backups go: robots/<robot name>/, named after the Hub (its Wi-Fi name).
ROBOT = "robots/FTC-TEST-RC"


def git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    assert proc.returncode == 0, f"git {' '.join(args)}: {proc.stderr}"
    return proc.stdout.strip()


@pytest.fixture
def hub(tmp_path):
    h = FakeHub(tmp_path)
    yield h
    h.close()


@pytest.fixture
def robot_repo(tmp_path) -> Path:
    origin = tmp_path / "origin.git"
    repo = tmp_path / "robot"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.name", "Test Student")
    git(repo, "config", "user.email", "student@example.invalid")
    git(repo, "config", "core.autocrlf", "false")
    git(repo, "config", "commit.gpgsign", "false")
    (repo / "README.md").write_text("robot code\n")
    git(repo, "add", "README.md")
    git(repo, "commit", "-q", "-m", "init")
    git(repo, "remote", "add", "origin", str(origin))
    git(repo, "push", "-q", "-u", "origin", "main")
    return repo


@pytest.fixture
def make_config(tmp_path, hub, robot_repo):
    def factory(**overrides) -> dict:
        raw = {
            "helper_token": TOKEN,
            "code_repo_path": str(robot_repo),
            "hub_ssid": hub.hub_ssid,
            "internet_ssid": "PitHotspot",
            "hub_host": "127.0.0.1",
            "hub_http_port": hub.port,
            "adb_path": hub.adb_path,
            "wifi_tool_dir": str(hub.bin),
            "backups_dir": str(tmp_path / "backups"),
            "wifi_settle_s": 0,
            "hub_poll_tries": 100,
            "hub_poll_interval_s": 0.02,
            "push_wait_s": 0,
            "command_timeout_s": 30,
            "cache_dir": str(tmp_path / "cache"),
            # Pictures need a browser and the Hub's editor files; tests in
            # test_pictures.py turn them on.
            "blocks_pictures": False,
            "robot_config": False,
        }
        raw.update(overrides)
        return raw
    return factory


class Client:
    def __init__(self, port: int):
        self.port = port

    def request(self, method: str, path: str, body=None, token: str | None = TOKEN,
                headers: dict | None = None, timeout: float = 60):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        h = {}
        if token is not None:
            h["X-FTC-Token"] = token
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        h.update(headers or {})
        conn.request(method, path, body=data, headers=h)
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
        payload = json.loads(raw) if raw else None
        return resp.status, payload, dict(resp.getheaders())

    def get(self, path, **kw):
        status, payload, _ = self.request("GET", path, **kw)
        return status, payload

    def post(self, path, body, **kw):
        status, payload, _ = self.request("POST", path, body, **kw)
        return status, payload

    def sync(self, note="Tuned intake", status="tested on bot", **kw):
        body = {"note": note, "status": status, "push": False, "autoWifi": False}
        body.update(kw)
        return self.post("/sync", body)


@pytest.fixture
def start_helper(make_config):
    servers = []

    def start(**overrides):
        cfg = lh.build_config(make_config(**overrides))
        helper = lh.Helper(cfg, log=lambda m: None)
        srv = lh.make_server(helper, port=0)
        t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        t.start()
        servers.append(srv)
        return Client(srv.port), helper

    yield start
    for srv in servers:
        srv.shutdown()
        srv.server_close()


@pytest.fixture
def client(start_helper):
    c, _ = start_helper()
    return c
