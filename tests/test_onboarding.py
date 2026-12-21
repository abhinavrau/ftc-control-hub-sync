"""First-run setup from the extension: setup mode, /setup, pairing and /pair."""
from __future__ import annotations

import json
import os
import threading

import pytest

import local_helper as lh
from conftest import Client, git

EXT = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
OTHER_EXT = "chrome-extension://pppppppppppppppppppppppppppppppp"
SYNC = {"note": "Tuned intake", "status": "tested on bot", "push": False, "autoWifi": False}


@pytest.fixture
def setup_server(tmp_path, make_config):
    """A helper started like main() does: from a config file, maybe in setup mode."""
    servers = []

    def start(raw: dict | None = None, drop=("helper_token", "code_repo_path"), pairing=False):
        path = tmp_path / "config.local.json"
        if raw is None:
            raw = make_config(repo_search_dirs=[str(tmp_path)])
            for key in drop:
                raw.pop(key, None)
        path.write_text(json.dumps(raw))
        tool_root = tmp_path / "tool"
        tool_root.mkdir(exist_ok=True)
        setup = lh.Setup(path, tool_root=tool_root, log=lambda m: None, pairing=pairing)
        cfg = setup.try_load()
        helper = lh.Helper(cfg, log=lambda m: None) if cfg else None
        srv = lh.make_server(helper, port=0, setup=setup)
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        servers.append(srv)
        return Client(srv.port), srv, path

    yield start
    for srv in servers:
        srv.shutdown()
        srv.server_close()


def ext(origin=EXT):
    return {"Origin": origin}


def test_no_token_starts_in_setup_mode(setup_server):
    c, srv, _ = setup_server()
    assert srv.helper is None
    status, body = c.get("/status", token=None, headers=ext())
    assert status == 200
    assert body["setupNeeded"] is True and "helper_token is missing" in body["setupProblem"]
    status, body = c.post("/sync", {"note": "x", "status": "tested on bot"}, token="t" * 32, headers=ext())
    assert status == 503 and body["code"] == "setup_needed"


def test_setup_info_lists_robot_repos_and_wifi(setup_server, robot_repo, hub, tmp_path):
    other = tmp_path / "homework"
    other.mkdir()
    git(other, "init", "-q")
    hub.set(network="FTC-1234-RC")
    c, _, _ = setup_server()
    status, info = c.get("/setup", token=None, headers=ext())
    assert status == 200, info
    names = [r["name"] for r in info["repos"]]
    assert names[0] == "robot" and "homework" in names  # robot-looking repo first
    assert info["repos"][0]["robot"] is True and info["repos"][0]["remote"].endswith("origin.git")
    assert info["git"]["found"] and info["adb"]["found"]
    assert info["wifiNow"] == "FTC-1234-RC"
    assert info["configured"] is False


def test_setup_writes_config_pins_origin_and_returns_token(setup_server, robot_repo):
    c, srv, path = setup_server()
    status, body = c.post("/setup", {"codeRepoPath": str(robot_repo), "hubSsid": "FTC-9-RC",
                                     "internetSsid": "School", "autoWifi": True},
                          token=None, headers=ext())
    assert status == 200, body
    token = body["token"]
    assert len(token) >= 24
    saved = json.loads(path.read_text())
    assert saved["helper_token"] == token
    assert saved["allowed_origins"] == [EXT]
    assert saved["hub_ssid"] == "FTC-9-RC" and saved["auto_wifi"] is True
    if os.name != "nt":
        assert path.stat().st_mode & 0o777 == 0o600
    assert srv.helper is not None  # no restart needed
    status, st = c.get("/status", token=None, headers=ext())
    assert st["setupNeeded"] is False
    status, body = c.post("/sync", SYNC, token=token, headers=ext())
    assert status == 200, body
    # Setup is closed now: a second extension is refused, and so is setup without the token.
    status, body = c.get("/status", token=None, headers=ext(OTHER_EXT))
    assert status == 403 and body["code"] == "not_paired"
    status, body = c.post("/setup", {"codeRepoPath": str(robot_repo)}, token=None, headers=ext())
    assert status == 401


def test_pair_gives_the_token_back_only_to_the_pinned_extension(setup_server, robot_repo):
    c, _, _ = setup_server()
    _, body = c.post("/setup", {"codeRepoPath": str(robot_repo)}, token=None, headers=ext())
    status, again = c.post("/pair", {}, token=None, headers=ext())
    assert status == 200 and again["token"] == body["token"]
    status, _ = c.post("/pair", {}, token=None)  # no Origin: not an extension
    assert status == 403


def test_pair_refused_when_nothing_is_pinned(setup_server):
    c, _, _ = setup_server(drop=())  # an older hand-written config: token, no pinned origin
    status, body = c.post("/pair", {}, token=None, headers=ext())
    assert status == 403 and body["code"] == "not_paired"


def test_setup_rejects_the_wrong_folder(setup_server, tmp_path):
    c, srv, path = setup_server()
    plain = tmp_path / "plain"
    plain.mkdir()
    status, body = c.post("/setup", {"codeRepoPath": str(plain)}, token=None, headers=ext())
    assert status == 400 and "not a Git repository" in body["error"]
    status, body = c.post("/setup", {}, token=None, headers=ext())
    assert status == 400
    assert srv.helper is None and "helper_token" not in json.loads(path.read_text())


def test_setup_keeps_an_existing_token_and_settings(setup_server, robot_repo, make_config):
    raw = make_config(hub_ssid="Kept-RC")
    del raw["code_repo_path"]
    c, _, path = setup_server(raw=raw)
    _, body = c.post("/setup", {"codeRepoPath": str(robot_repo)}, token=None, headers=ext())
    assert body["token"] == raw["helper_token"]
    assert json.loads(path.read_text())["hub_ssid"] == "Kept-RC"


def test_paired_extension_can_change_the_repo_with_its_token(setup_server, robot_repo, tmp_path):
    c, srv, path = setup_server()
    _, body = c.post("/setup", {"codeRepoPath": str(robot_repo)}, token=None, headers=ext())
    second = tmp_path / "robot2"
    second.mkdir()
    git(second, "init", "-q")
    status, info = c.get("/setup", token=body["token"])  # Chrome sends no Origin on GET
    assert status == 200
    status, _ = c.get("/setup", token="x" * 32)
    assert status == 401
    status, info = c.get("/setup", token=body["token"], headers=ext())
    assert status == 200 and info["configured"] and info["codeRepoPath"] == str(robot_repo.resolve())
    status, again = c.post("/setup", {"codeRepoPath": str(second)}, token=body["token"], headers=ext())
    assert status == 200 and again["token"] == body["token"]
    assert srv.helper.repo == second.resolve()
    assert json.loads(path.read_text())["allowed_origins"] == [EXT]


def test_pair_flag_lets_a_new_extension_pair(setup_server, robot_repo, make_config):
    raw = make_config(allowed_origins=[EXT])
    c, _, path = setup_server(raw=raw, pairing=True)
    status, st = c.get("/status", token=None, headers=ext(OTHER_EXT))
    assert status == 200 and st["setupNeeded"] is False and st["pairing"] is True
    status, body = c.post("/pair", {}, token=None, headers=ext(OTHER_EXT))
    assert status == 403 and body["pairing"] is True
    status, _ = c.post("/sync", SYNC, token=raw["helper_token"], headers=ext(OTHER_EXT))
    assert status == 401  # not paired yet
    _, info = c.get("/setup", token=None, headers=ext(OTHER_EXT))
    assert info["codeRepoPath"] == str(robot_repo.resolve())
    status, body = c.post("/setup", {"codeRepoPath": info["codeRepoPath"]}, token=None, headers=ext(OTHER_EXT))
    assert status == 200 and body["token"] == raw["helper_token"]
    assert json.loads(path.read_text())["allowed_origins"] == [EXT, OTHER_EXT]
    status, _ = c.get("/status", token=None, headers=ext("chrome-extension://" + "q" * 32))
    assert status == 403  # pairing closes after one extension


def test_clone_link_must_be_github(setup_server):
    c, _, _ = setup_server()
    status, body = c.post("/setup", {"cloneUrl": "https://evil.example/x/y"}, token=None, headers=ext())
    assert status == 400 and "GitHub link" in body["error"]


def test_current_ssid_parsing(hub):
    hub.set(network="Pit Wi-Fi")
    raw = {"wifi_tool_dir": str(hub.bin)}
    for plat in ("win32", "darwin", "linux"):
        assert lh.current_ssid(raw, plat) == "Pit Wi-Fi", plat
    hub.set(network="")
    for plat in ("win32", "darwin", "linux"):
        assert lh.current_ssid(raw, plat) is None, plat


def test_current_ssid_on_macos_15(hub):
    """networksetup can't see the network there; ipconfig names it unless redacted."""
    raw = {"wifi_tool_dir": str(hub.bin)}
    hub.set(network="17346-CH-G", mac_hides="networksetup")
    assert lh.current_ssid(raw, "darwin") == "17346-CH-G"
    hub.set(network="17346-CH-G", mac_hides="redacted")
    assert lh.current_ssid(raw, "darwin") is None
    hub.set(network="", mac_hides="networksetup")
    assert lh.current_ssid(raw, "darwin") is None


def test_setup_keeps_mac_wifi_passwords_in_the_helper(setup_server, robot_repo):
    c, _, path = setup_server()
    body = {"codeRepoPath": str(robot_repo), "hubSsid": "17346-CH-G", "internetSsid": "School",
            "hubWifiPassword": "robot-secret", "internetWifiPassword": "school-secret"}
    status, out = c.post("/setup", body, token=None, headers=ext())
    assert status == 200, out
    saved = json.loads(path.read_text())
    assert saved["wifi_passwords"] == {"17346-CH-G": "robot-secret", "School": "school-secret"}
    token = out["token"]
    status, info = c.get("/setup", token=token, headers=ext())
    assert info["wifiPasswordSaved"] == {"hub": True, "internet": True}
    assert "secret" not in json.dumps(info) and "secret" not in json.dumps(out)
    # Blank keeps the saved password; a new network starts without one.
    body = dict(body, internetSsid="Pit", hubWifiPassword="", internetWifiPassword="")
    status, _ = c.post("/setup", body, token=token, headers=ext())
    assert status == 200
    assert json.loads(path.read_text())["wifi_passwords"]["17346-CH-G"] == "robot-secret"
    _, info = c.get("/setup", token=token, headers=ext())
    assert info["wifiPasswordSaved"] == {"hub": True, "internet": False}


def test_wifi_password_needs_a_name(setup_server, robot_repo):
    c, _, _ = setup_server()
    status, body = c.post("/setup", {"codeRepoPath": str(robot_repo), "hubSsid": "", "hubWifiPassword": "x"},
                          token=None, headers=ext())
    assert status == 400 and "Wi-Fi name" in body["error"]
