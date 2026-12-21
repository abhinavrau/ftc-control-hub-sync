"""Layer 2: real HTTP, real git, fake Hub (fake adb, fake port 8080, fake Wi-Fi tools)."""
from __future__ import annotations

import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

import local_helper as lh
from conftest import TEAMCODE, TOKEN, git

JAVA_DIR = "java/src/org/firstinspires/ftc/teamcode"

AUTO_BLUE = """package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.eventloop.opmode.Autonomous;
import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode;

@Autonomous(name = "Auto Blue")
public class AutoBlue extends LinearOpMode {
    DriveSubsystem drive;
    public void runOpMode() { drive = new DriveSubsystem(); }
}
"""
DRIVE = """package org.firstinspires.ftc.teamcode;

public class DriveSubsystem {
    public DriveSubsystem() {}
}
"""
TELE = """package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.eventloop.opmode.TeleOp;

@TeleOp(name = "Tele Main")
public class TeleMain {}
"""


def seed(hub):
    hub.put("/sdcard/FIRST/blocks/BlueClose.blk", "<xml>blue</xml>")
    hub.put("/sdcard/FIRST/blocks/RedFar.blk", "<xml>red</xml>")
    hub.put(f"{TEAMCODE}/AutoBlue.java", AUTO_BLUE)
    hub.put(f"{TEAMCODE}/DriveSubsystem.java", DRIVE)
    hub.put(f"{TEAMCODE}/TeleMain.java", TELE)


def head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD")


def tracked(repo: Path) -> list[str]:
    return git(repo, "ls-files").splitlines()


# ---- startup and config -------------------------------------------------------

def _start_main(tmp_path, cfg: dict) -> tuple[subprocess.Popen, str]:
    """Run the helper's main() in a process; return it with its first log lines."""
    import json
    path = tmp_path / "cfg.json"
    path.write_text(json.dumps(cfg))
    script = Path(lh.__file__)
    proc = subprocess.Popen([sys.executable, str(script), "--config", str(path)],
                            stderr=subprocess.PIPE, text=True)
    lines = []
    for _ in range(6):
        line = proc.stderr.readline()
        if not line:
            break
        lines.append(line)
        if "Not set up yet" in line or "Robot repo" in line:
            break
    return proc, "".join(lines)


@pytest.mark.parametrize("token,needle", [
    (None, "helper_token is missing"),
    ("", "helper_token is missing"),
    ("REPLACE_ME_with_32+_random_characters", "placeholder"),
    ("short", "at least 24"),
])
def test_bad_token_starts_in_setup_mode(tmp_path, make_config, token, needle):
    cfg = make_config(helper_port=0)
    if token is None:
        del cfg["helper_token"]
    else:
        cfg["helper_token"] = token
    with pytest.raises(lh.ConfigError, match=re.escape(needle)):
        lh.build_config(cfg)
    proc, out = _start_main(tmp_path, cfg)
    try:
        assert proc.poll() is None, out  # still running, waiting for the extension
        assert "Not set up yet" in out and needle in out
    finally:
        proc.kill()
        proc.wait(timeout=10)


def test_refuses_bad_repo_paths(tmp_path, make_config):
    not_git = tmp_path / "plain"
    not_git.mkdir()
    with pytest.raises(lh.ConfigError, match="not a Git repository"):
        lh.build_config(make_config(code_repo_path=str(not_git)))
    with pytest.raises(lh.ConfigError, match="does not exist"):
        lh.build_config(make_config(code_repo_path=str(tmp_path / "nope")))
    with pytest.raises(lh.ConfigError, match="missing"):
        cfg = make_config()
        del cfg["code_repo_path"]
        lh.build_config(cfg)


def test_refuses_tool_repo_as_code_repo(tmp_path, make_config):
    tool = tmp_path / "tool"
    tool.mkdir()
    subprocess.run(["git", "init", "-q", str(tool)], check=True)
    with pytest.raises(lh.ConfigError, match="sync tool's own repo"):
        lh.build_config(make_config(code_repo_path=str(tool)), tool_root=tool)


def test_refuses_backups_inside_robot_repo(make_config, robot_repo):
    with pytest.raises(lh.ConfigError, match="inside the robot repo"):
        lh.build_config(make_config(backups_dir=str(robot_repo / "backups")))


def test_missing_config_file_message(tmp_path):
    with pytest.raises(lh.ConfigError, match="config.local.example.json"):
        lh.load_config_file(tmp_path / "config.local.json")


# ---- loopback, token, origin, host ----------------------------------------------

def _lan_ip() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
    except OSError:
        return None
    return None if ip.startswith("127.") else ip


def test_loopback_only(start_helper):
    client, _ = start_helper()
    ip = _lan_ip()
    if ip is None:
        pytest.skip("no non-loopback address on this machine")
    with pytest.raises(OSError):
        socket.create_connection((ip, client.port), timeout=1).close()


def test_server_binds_loopback(start_helper):
    from http.server import ThreadingHTTPServer
    client, helper = start_helper()
    srv = lh.make_server(helper, port=0)
    try:
        assert isinstance(srv, ThreadingHTTPServer)
        assert srv.server_address[0] == "127.0.0.1"
    finally:
        srv.server_close()


@pytest.mark.parametrize("token", [None, "", "wrong" * 8, TOKEN + "x"])
def test_posts_need_the_token(client, hub, robot_repo, token):
    seed(hub)
    before = head(robot_repo)
    for path, body in (("/sync", {"note": "x", "status": "compiles only"}),
                       ("/restore", {"commitHash": "abcd", "newName": "R", "files": ["blocks/A.blk"]})):
        status, payload = client.post(path, body, token=token)
        assert status == 401
        assert payload["code"] == "unauthorized" and payload["success"] is False
    assert head(robot_repo) == before
    assert hub.adb_log() == []


@pytest.mark.parametrize("origin", ["https://example.com", "http://127.0.0.1:47821", "null", "file://"])
@pytest.mark.parametrize("method,path", [("GET", "/status"), ("GET", "/commits"), ("POST", "/sync"), ("OPTIONS", "/sync")])
def test_web_page_origins_get_403(client, origin, method, path):
    body = {"note": "x", "status": "compiles only"} if method == "POST" else None
    status, payload, headers = client.request(method, path, body, headers={"Origin": origin})
    assert status == 403
    assert payload["code"] == "bad_origin"
    assert not any(h.lower().startswith("access-control-") for h in headers)


@pytest.mark.parametrize("origin", ["chrome-extension://abcdefghijklmnop", "moz-extension://1234-5678"])
def test_extension_origins_allowed_without_cors_headers(client, origin):
    status, payload, headers = client.request("GET", "/status", headers={"Origin": origin})
    assert status == 200 and payload["helper"] == "online"
    assert not any(h.lower().startswith("access-control-") for h in headers)
    status, _, headers = client.request("OPTIONS", "/sync", headers={"Origin": origin})
    assert status == 204
    assert not any(h.lower().startswith("access-control-") for h in headers)


def test_allowed_origins_pin(start_helper):
    client, _ = start_helper(allowed_origins=["chrome-extension://good"])
    assert client.request("GET", "/status", headers={"Origin": "chrome-extension://good"})[0] == 200
    assert client.request("GET", "/status", headers={"Origin": "chrome-extension://evil"})[0] == 403


@pytest.mark.parametrize("host", ["evil.test", "evil.test:{port}", "127.0.0.1", "192.168.1.5:{port}", "127.0.0.1:1"])
def test_dns_rebinding_blocked(client, host):
    status, payload, _ = client.request("GET", "/commits", headers={"Host": host.format(port=client.port)})
    assert status == 403 and payload["code"] == "bad_origin"


def test_localhost_host_ok(client):
    status, _, _ = client.request("GET", "/status", headers={"Host": f"localhost:{client.port}"})
    assert status == 200


def test_unknown_endpoint_and_bad_json(client):
    assert client.get("/nope")[0] == 404
    status, payload = client.post("/sync", None)  # no body: treated as {}, so note is missing
    assert status == 400 and payload["code"] == "bad_request"
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", client.port, timeout=10)
    conn.request("POST", "/sync", body=b"{not json", headers={"X-FTC-Token": TOKEN})
    resp = conn.getresponse()
    import json
    data = json.loads(resp.read())
    assert resp.status == 400 and data["code"] == "bad_request"


# ---- status and commits ---------------------------------------------------------

def test_status_reports_hub(client, hub):
    status, payload = client.get("/status")
    assert status == 200
    assert payload["hubReachable"] is True and payload["busy"] is False
    assert payload["tokenConfigured"] is True and payload["lastOperation"] is None
    hub.down()
    assert client.get("/status")[1]["hubReachable"] is False


def test_commits_lists_last_15(client, robot_repo):
    for i in range(20):
        (robot_repo / "README.md").write_text(f"v{i}\n")
        git(robot_repo, "commit", "-q", "-am", f"change {i} | with pipe")
    status, payload = client.get("/commits")
    assert status == 200
    assert len(payload["commits"]) == 15
    assert payload["commits"][0]["message"] == "change 19 | with pipe"
    assert payload["commits"][0]["author"] == "Test Student"


def test_commits_show_who_made_each_backup(client, hub, robot_repo, tmp_path):
    seed(hub)
    teammate_pushes(tmp_path, "notes.txt", "hi\n")
    status, payload = client.sync(push=True)
    assert status == 200 and payload["pushed"] is True, payload
    commits = client.get("/commits")[1]["commits"]
    assert [c["author"] for c in commits[:2]] == ["Test Student", "Teammate"]


def test_commits_empty_repo(start_helper, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    git(empty, "init", "-q")
    client, _ = start_helper(code_repo_path=str(empty))
    assert client.get("/commits") == (200, {"commits": []})


# ---- sync -----------------------------------------------------------------------

def test_offline_sync_commits_without_wifi(client, hub, robot_repo):
    seed(hub)
    status, payload = client.sync(note="Adjusted intake", status="tested on bot")
    assert status == 200, payload
    assert payload["success"] is True and payload["committed"] is True
    assert payload["commitMessage"] == "Adjusted intake - tested on bot"
    assert payload["commitHash"] == git(robot_repo, "rev-parse", "--short", "HEAD")
    assert payload["filesTransferred"] == 5
    assert payload["pushed"] is False and payload["pushError"] is None
    assert lh.TS_DIR_RE.match(payload["timestamp"])
    assert hub.wifi_log() == []
    files = tracked(robot_repo)
    assert "blocks/BlueClose.blk" in files and f"{JAVA_DIR}/AutoBlue.java" in files
    assert git(robot_repo, "log", "-1", "--pretty=%s") == "Adjusted intake - tested on bot"


def test_adb_commands_target_the_hub(client, hub):
    seed(hub)
    client.sync()
    log = hub.adb_log()
    assert log[0] == {"device": None, "args": ["connect", "127.0.0.1:5555"]}
    pulls = [e for e in log if e["args"][0] == "pull"]
    assert [p["args"][1] for p in pulls] == ["/sdcard/FIRST/blocks", "/sdcard/FIRST/java/src"]
    assert all(p["device"] == "127.0.0.1:5555" for p in pulls)


def test_bad_sync_requests(client, hub, robot_repo):
    seed(hub)
    before = head(robot_repo)
    for body in ({"note": "", "status": "tested on bot"},
                 {"note": "ok", "status": "works"},
                 {"note": "a\nb", "status": "compiles only"},
                 {"note": "ok", "status": "compiles only", "push": "yes"}):
        status, payload = client.post("/sync", body)
        assert status == 400 and payload["code"] == "bad_request", body
    assert head(robot_repo) == before


def test_no_change_sync(client, hub, robot_repo):
    seed(hub)
    assert client.sync()[1]["committed"] is True
    before = head(robot_repo)
    status, payload = client.sync()
    assert status == 200
    assert payload["committed"] is False
    assert payload["commitHash"] is None and payload["commitMessage"] is None
    assert head(robot_repo) == before


def test_deletions_sync(client, hub, robot_repo):
    seed(hub)
    client.sync()
    hub.remove("/sdcard/FIRST/blocks/RedFar.blk")
    hub.remove(f"{TEAMCODE}/TeleMain.java")
    status, payload = client.sync(note="Removed old programs", status="compiles only")
    assert payload["committed"] is True
    files = tracked(robot_repo)
    assert "blocks/RedFar.blk" not in files
    assert f"{JAVA_DIR}/TeleMain.java" not in files
    assert "blocks/BlueClose.blk" in files


def test_empty_hub_sync(client, hub, robot_repo):
    status, payload = client.sync()
    assert status == 200 and payload["committed"] is False and payload["filesTransferred"] == 0


def test_other_repo_files_untouched(client, hub, robot_repo):
    seed(hub)
    (robot_repo / "notes.txt").write_text("not staged\n")
    (robot_repo / "staged.txt").write_text("staged\n")
    git(robot_repo, "add", "staged.txt")
    client.sync()
    assert "notes.txt" not in tracked(robot_repo)
    assert "staged.txt" not in git(robot_repo, "show", "--name-only", "--pretty=", "HEAD").splitlines()
    assert "staged.txt" in git(robot_repo, "diff", "--cached", "--name-only")


def test_backups_never_committed_and_pruned(start_helper, hub, robot_repo, tmp_path):
    client, _ = start_helper(backup_keep=3)
    seed(hub)
    for i in range(10):
        hub.put("/sdcard/FIRST/blocks/Counter.blk", f"<xml>{i}</xml>")
        assert client.sync(note=f"sync {i}")[0] == 200
    assert git(robot_repo, "ls-files", "backups") == ""
    assert not any(p.startswith("backups") for p in tracked(robot_repo))
    kept = sorted(p.name for p in (tmp_path / "backups").iterdir())
    assert len(kept) == 3
    assert all(lh.TS_DIR_RE.match(k) for k in kept)
    newest = tmp_path / "backups" / max(kept, key=lh.backup_sort_key)
    assert (newest / "blocks" / "Counter.blk").read_text() == "<xml>9</xml>"


@pytest.mark.parametrize("fault", [{"fail_pull": ["src"]}, {"fail_pull": ["blocks"]}, {"drop_mid_pull": True}])
def test_partial_pull_refused(client, hub, robot_repo, fault):
    seed(hub)
    client.sync()
    before = head(robot_repo)
    hub.put("/sdcard/FIRST/blocks/New.blk", "<xml/>")
    hub.set(**fault)
    status, payload = client.sync(note="should not commit")
    assert status == 502
    assert payload["code"] == "adb_failed"
    assert "Nothing was committed" in payload["error"]
    assert "adb: error" in payload["error"]  # the real adb message reaches the student
    assert head(robot_repo) == before
    assert git(robot_repo, "status", "--porcelain") == ""


def test_failed_syncs_do_not_push_out_good_backups(start_helper, hub, tmp_path):
    client, _ = start_helper(backup_keep=2)
    seed(hub)
    good = []
    for i in range(2):
        hub.put("/sdcard/FIRST/blocks/Counter.blk", f"<xml>{i}</xml>")
        good.append(client.sync(note=f"good {i}")[1]["timestamp"])
    hub.set(fail_pull=["src"])
    for _ in range(3):
        assert client.sync(note="fails")[0] == 502
    assert sorted(p.name for p in (tmp_path / "backups").iterdir()) == sorted(good)


def test_hub_down_without_auto_wifi(client, hub, robot_repo):
    hub.down()
    before = head(robot_repo)
    status, payload = client.sync()
    assert status == 502 and payload["code"] == "hub_unreachable"
    assert "Wi-Fi" in payload["error"]
    assert hub.wifi_log() == []
    assert head(robot_repo) == before


def test_adb_missing_reported(start_helper, hub, tmp_path):
    client, _ = start_helper(adb_path=str(tmp_path / "no-such-adb"))
    status, payload = client.sync()
    assert status == 502 and payload["code"] == "adb_failed"
    assert "Platform Tools" in payload["error"]


def test_git_commit_failure_reported(client, hub, robot_repo):
    seed(hub)
    hook = robot_repo / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\necho 'hook says no' >&2\nexit 1\n")
    hook.chmod(0o755)
    status, payload = client.sync()
    assert status == 500 and payload["code"] == "git_failed"
    assert "hook says no" in payload["error"]


# ---- Wi-Fi ----------------------------------------------------------------------

EXPECTED_WIFI = {
    "win32": {"tool": "netsh", "args": ["wlan", "connect", "name={ssid}"]},
    "darwin": {"tool": "networksetup", "args": ["-setairportnetwork", "en0", "{ssid}"]},
    "linux": {"tool": "nmcli", "args": ["device", "wifi", "connect", "{ssid}"]},
}


def expected_wifi(ssid: str) -> dict:
    key = "linux" if sys.platform.startswith("linux") else sys.platform
    e = EXPECTED_WIFI[key]
    return {"tool": e["tool"], "args": [a.format(ssid=ssid) for a in e["args"]]}


def test_auto_wifi_switches_to_hub_then_syncs(client, hub, robot_repo):
    seed(hub)
    hub.down()
    status, payload = client.sync(autoWifi=True)
    assert status == 200, payload
    assert payload["committed"] is True
    assert hub.wifi_log() == [expected_wifi(hub.hub_ssid)]


def test_socket_polled_before_switching(client, hub):
    seed(hub)
    status, _ = client.sync(autoWifi=True)
    assert status == 200
    assert hub.wifi_log() == []  # Hub port answered, so no switch


def test_auto_wifi_hub_never_appears(start_helper, hub):
    client, _ = start_helper(hub_poll_tries=3)
    hub.down()
    hub.set(hub_ssid="SomeOtherNetwork")  # switching to our SSID will not bring the Hub up
    status, payload = client.sync(autoWifi=True, hubSsid="FTC-TEST-RC")
    assert status == 502 and payload["code"] == "hub_unreachable"
    assert "did not answer" in payload["error"]


def test_auto_wifi_command_failure_reported(start_helper, hub):
    client, _ = start_helper(hub_poll_tries=3)
    hub.down()
    hub.set(wifi_fail=True)
    status, payload = client.sync(autoWifi=True)
    assert status == 502 and payload["code"] == "hub_unreachable"
    assert "could not connect to the network" in payload["error"]


def test_quiet_wifi_failure_reported_at_once(start_helper, hub):
    """macOS networksetup prints 'Could not find network' but exits 0."""
    client, _ = start_helper(hub_poll_tries=50, hub_poll_interval_s=0.2)
    hub.down()
    hub.set(wifi_fail_quiet=True)
    t0 = time.time()
    status, payload = client.sync(autoWifi=True, hubSsid="FTC-TEST-RC")
    assert status == 502 and payload["code"] == "hub_unreachable"
    assert "Could not switch Wi-Fi to 'FTC-TEST-RC': Could not find network" in payload["error"]
    assert time.time() - t0 < 5


def test_quiet_internet_wifi_failure_names_the_network(client, hub, robot_repo, tmp_path):
    seed(hub)
    before = git(tmp_path / "origin.git", "rev-parse", "main")
    hub.set(wifi_fail_quiet=True)
    status, payload = client.sync(autoWifi=True, push=True, internetSsid="PitHotspot")
    assert status == 200 and payload["committed"] is True and payload["pushed"] is False
    assert "Could not switch Wi-Fi to 'PitHotspot'" in payload["pushError"]
    assert git(tmp_path / "origin.git", "rev-parse", "main") == before


def test_mac_switch_passes_the_saved_password(start_helper, monkeypatch):
    _, helper = start_helper(wifi_passwords={"PitHotspot": "hunter22"})
    monkeypatch.setattr(lh.sys, "platform", "darwin")
    assert helper.wifi_command("PitHotspot")[1:] == ["-setairportnetwork", "en0", "PitHotspot", "hunter22"]
    assert helper.wifi_command("Other")[1:] == ["-setairportnetwork", "en0", "Other"]
    monkeypatch.setattr(lh.sys, "platform", "win32")
    assert "hunter22" not in helper.wifi_command("PitHotspot")


def test_mac_switch_failure_without_password_says_what_to_do(start_helper, hub, monkeypatch):
    client, _ = start_helper()
    monkeypatch.setattr(lh.sys, "platform", "darwin")
    hub.down()
    hub.set(wifi_fail_quiet=True)
    status, payload = client.sync(autoWifi=True, hubSsid="FTC-TEST-RC")
    assert status == 502 and "needs the password for 'FTC-TEST-RC'" in payload["error"]


def test_push_switches_to_internet_and_back(client, hub, robot_repo, tmp_path):
    seed(hub)
    status, payload = client.sync(autoWifi=True, push=True, internetSsid="PitHotspot")
    assert status == 200, payload
    assert payload["pushed"] is True and payload["pushError"] is None
    assert hub.wifi_log() == [expected_wifi("PitHotspot"), expected_wifi(hub.hub_ssid)]
    assert git(tmp_path / "origin.git", "rev-parse", "main") == head(robot_repo)
    # The adb link is closed before leaving the Hub's Wi-Fi, so the Hub's side can't get stuck.
    assert [e["args"][0] for e in hub.adb_log()].count("disconnect") == 1


# ---- push -----------------------------------------------------------------------

def test_push_to_bare_origin(client, hub, robot_repo, tmp_path):
    seed(hub)
    status, payload = client.sync(push=True)
    assert payload["pushed"] is True
    assert git(tmp_path / "origin.git", "rev-parse", "main") == head(robot_repo)


def test_push_failure_still_200_with_reason(client, hub, robot_repo, tmp_path):
    seed(hub)
    git(robot_repo, "remote", "set-url", "origin", str(tmp_path / "missing.git"))
    status, payload = client.sync(push=True)
    assert status == 200
    assert payload["committed"] is True
    assert payload["pushed"] is False
    assert payload["pushError"] and "missing.git" in payload["pushError"]


def test_push_refused_on_detached_head(client, hub, robot_repo):
    seed(hub)
    git(robot_repo, "checkout", "-q", "--detach")
    status, payload = client.sync(push=True)
    assert status == 200 and payload["committed"] is True
    assert payload["pushed"] is False and "detached HEAD" in payload["pushError"]


def teammate_pushes(tmp_path: Path, path: str, text: str, name: str = "mate") -> str:
    """Another laptop clones origin, changes one file, and pushes."""
    mate = tmp_path / name
    subprocess.run(["git", "clone", "-q", str(tmp_path / "origin.git"), str(mate)], check=True)
    git(mate, "config", "user.name", "Teammate")
    git(mate, "config", "user.email", "mate@example.invalid")
    git(mate, "config", "commit.gpgsign", "false")
    f = mate / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    git(mate, "add", path)
    git(mate, "commit", "-q", "-m", f"Teammate changed {path}")
    git(mate, "push", "-q", "origin", "main")
    return head(mate)


def test_push_pulls_teammates_backups_first(client, hub, robot_repo, tmp_path):
    seed(hub)
    mate_commit = teammate_pushes(tmp_path, "notes.txt", "from the other laptop\n")
    status, payload = client.sync(push=True)
    assert status == 200, payload
    assert payload["pushed"] is True and payload["pushError"] is None
    origin_main = git(tmp_path / "origin.git", "rev-parse", "main")
    assert origin_main == head(robot_repo)
    assert payload["commitHash"] and origin_main.startswith(payload["commitHash"])
    git(robot_repo, "merge-base", "--is-ancestor", mate_commit, "HEAD")
    assert (robot_repo / "notes.txt").read_text() == "from the other laptop\n"


def test_push_conflict_keeps_backup_and_explains(client, hub, robot_repo, tmp_path):
    seed(hub)
    status, payload = client.sync()
    assert status == 200 and payload["committed"] is True
    java = git(robot_repo, "ls-files", "*AutoBlue.java")
    teammate_pushes(tmp_path, java, "// changed on the other laptop\n")
    hub.put(f"{TEAMCODE}/AutoBlue.java", "// changed on this Hub\n")
    before = head(robot_repo)
    status, payload = client.sync(push=True)
    assert status == 200, payload
    assert payload["committed"] is True and payload["pushed"] is False
    assert "teammate" in payload["pushError"] and "still saved" in payload["pushError"]
    assert git(robot_repo, "rev-parse", "HEAD~1") == before
    assert not (robot_repo / ".git" / "rebase-merge").exists()
    assert not (robot_repo / ".git" / "rebase-apply").exists()
    assert git(robot_repo, "status", "--porcelain", "--", java) == ""
    assert (robot_repo / java).read_text() == "// changed on this Hub\n"


def test_first_push_to_empty_github_repo(client, hub, robot_repo, tmp_path):
    seed(hub)
    git(tmp_path / "origin.git", "update-ref", "-d", "refs/heads/main")
    status, payload = client.sync(push=True)
    assert status == 200 and payload["pushed"] is True, payload
    assert git(tmp_path / "origin.git", "rev-parse", "main") == head(robot_repo)


# ---- get teammates' backups (POST /pull) ---------------------------------------------

def test_pull_gets_teammates_backups(client, robot_repo, tmp_path):
    teammate_pushes(tmp_path, "notes.txt", "one\n")
    teammate_pushes(tmp_path, "more.txt", "two\n", name="mate2")
    status, payload = client.post("/pull", {"autoWifi": False})
    assert status == 200, payload
    assert payload["success"] is True and payload["newBackups"] == 2
    assert head(robot_repo) == git(tmp_path / "origin.git", "rev-parse", "main")
    authors = [c["author"] for c in client.get("/commits")[1]["commits"]]
    assert authors[:2] == ["Teammate", "Teammate"]
    status, payload = client.post("/pull", {"autoWifi": False})
    assert status == 200 and payload["newBackups"] == 0


def test_pull_keeps_unpushed_backups_on_top(client, hub, robot_repo, tmp_path):
    seed(hub)
    assert client.sync()[1]["committed"] is True
    mine = git(robot_repo, "log", "-1", "--format=%s")
    teammate_pushes(tmp_path, "notes.txt", "hi\n")
    status, payload = client.post("/pull", {"autoWifi": False})
    assert status == 200 and payload["newBackups"] == 1, payload
    assert git(robot_repo, "log", "-1", "--format=%s") == mine
    assert git(robot_repo, "log", "-1", "--format=%s", "HEAD~1") == "Teammate changed notes.txt"


def test_pull_conflict_changes_nothing(client, hub, robot_repo, tmp_path):
    seed(hub)
    client.sync()
    java = git(robot_repo, "ls-files", "*AutoBlue.java")
    teammate_pushes(tmp_path, java, "// other laptop\n")
    hub.put(f"{TEAMCODE}/AutoBlue.java", "// this Hub\n")
    client.sync()
    before = head(robot_repo)
    status, payload = client.post("/pull", {"autoWifi": False})
    assert status == 502 and payload["code"] == "pull_failed"
    assert "teammate" in payload["error"]
    assert head(robot_repo) == before
    assert not (robot_repo / ".git" / "rebase-merge").exists()


def test_pull_into_repo_with_no_commits(start_helper, tmp_path, robot_repo):
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    git(fresh, "init", "-q", "-b", "main")
    git(fresh, "remote", "add", "origin", str(tmp_path / "origin.git"))
    client, _ = start_helper(code_repo_path=str(fresh))
    status, payload = client.post("/pull", {"autoWifi": False})
    assert status == 200 and payload["newBackups"] == 1, payload
    assert (fresh / "README.md").read_text() == "robot code\n"


def test_pull_without_github_says_so(client, robot_repo):
    git(robot_repo, "remote", "remove", "origin")
    status, payload = client.post("/pull", {"autoWifi": False})
    assert status == 409 and payload["code"] == "pull_failed"
    assert "isn't connected to GitHub" in payload["error"]


def test_pull_unreachable_github_fails_cleanly(client, robot_repo, tmp_path):
    git(robot_repo, "remote", "set-url", "origin", str(tmp_path / "missing.git"))
    status, payload = client.post("/pull", {"autoWifi": False})
    assert status == 502 and payload["code"] == "pull_failed"
    assert "missing.git" in payload["error"]


def test_pull_switches_to_internet_and_back(client, hub, robot_repo, tmp_path):
    teammate_pushes(tmp_path, "notes.txt", "hi\n")
    status, payload = client.post("/pull", {"autoWifi": True, "internetSsid": "PitHotspot"})
    assert status == 200 and payload["newBackups"] == 1, payload
    assert hub.wifi_log() == [expected_wifi("PitHotspot"), expected_wifi(hub.hub_ssid)]


def test_pull_needs_token(client):
    status, payload, _ = client.request("POST", "/pull", body={"autoWifi": False}, token=None)
    assert status == 401


def test_auto_push_config_default(start_helper, hub, tmp_path, robot_repo):
    client, _ = start_helper(auto_push=True)
    seed(hub)
    status, payload = client.post("/sync", {"note": "n", "status": "compiles only", "autoWifi": False})
    assert payload["pushed"] is True


# ---- locking ------------------------------------------------------------------------

def test_second_sync_gets_409_and_status_answers(client, hub, robot_repo):
    seed(hub)
    hub.set(delay_s=1.5)
    results = {}
    t = threading.Thread(target=lambda: results.setdefault("first", client.sync()))
    t.start()
    deadline = time.time() + 10
    while time.time() < deadline and not client.get("/status")[1]["busy"]:
        time.sleep(0.02)
    t0 = time.time()
    status, payload = client.sync(note="second")
    assert status == 409 and payload["code"] == "busy"
    restore_status, restore_payload = client.post(
        "/restore", {"commitHash": "abcd", "newName": "R", "files": ["blocks/x.blk"]})
    assert restore_status == 409 and restore_payload["code"] == "busy"
    s, st = client.get("/status")
    assert s == 200 and st["busy"] is True
    assert time.time() - t0 < 1.0, "409 and /status must answer immediately"
    t.join(30)
    assert results["first"][0] == 200
    st = client.get("/status")[1]
    assert st["busy"] is False
    assert st["lastOperation"]["kind"] == "sync"
    assert st["lastOperation"]["result"]["success"] is True
    assert st["lastOperation"]["result"]["commitHash"] == results["first"][1]["commitHash"]


def test_last_operation_records_errors(client, hub):
    hub.down()
    client.sync()
    last = client.get("/status")[1]["lastOperation"]
    assert last["kind"] == "sync" and last["result"]["code"] == "hub_unreachable"


# ---- restore ---------------------------------------------------------------------------

@pytest.fixture
def synced(client, hub, robot_repo):
    seed(hub)
    status, payload = client.sync(note="Snapshot", status="tested on bot")
    assert status == 200
    return payload["commitHash"]


def test_commit_files_lists_scope(client, synced):
    status, payload = client.get(f"/commits/{synced}/files")
    assert status == 200
    assert payload["files"] == [
        {"path": "blocks/BlueClose.blk", "kind": "blk"},
        {"path": "blocks/RedFar.blk", "kind": "blk"},
        {"path": f"{JAVA_DIR}/AutoBlue.java", "kind": "java"},
        {"path": f"{JAVA_DIR}/DriveSubsystem.java", "kind": "java"},
        {"path": f"{JAVA_DIR}/TeleMain.java", "kind": "java"},
    ]


def test_commit_files_unknown_commit(client, synced):
    assert client.get("/commits/deadbeef/files")[1]["code"] == "unknown_commit"
    assert client.get("/commits/--output=x/files")[1]["code"] == "unknown_commit"


def test_restore_picked_files_only(client, hub, robot_repo, synced):
    hub.remove("/sdcard/FIRST/blocks/BlueClose.blk")
    before = hub.files()
    status, payload = client.post("/restore", {
        "commitHash": synced, "newName": f"Restored_{synced}",
        "files": ["blocks/BlueClose.blk", f"{JAVA_DIR}/DriveSubsystem.java"]})
    assert status == 200, payload
    p = f"Restored_{synced}"
    assert payload["restoredCount"] == 2
    assert payload["restoredFiles"] == [f"{p}_BlueClose.blk", f"{p}_DriveSubsystem.java"]
    assert payload["javaRenamed"] == [f"{p}_DriveSubsystem.java"]
    after = hub.files()
    assert sorted(set(after) - set(before)) == sorted([
        f"blocks/{p}_BlueClose.blk", f"java/src/org/firstinspires/ftc/teamcode/{p}_DriveSubsystem.java"])
    assert hub.read(f"/sdcard/FIRST/blocks/{p}_BlueClose.blk") == "<xml>blue</xml>"
    java = hub.read(f"{TEAMCODE}/{p}_DriveSubsystem.java")
    assert f"public class {p}_DriveSubsystem" in java and f"public {p}_DriveSubsystem()" in java


def test_restore_renames_opmodes_and_references(client, hub, synced):
    status, payload = client.post("/restore", {
        "commitHash": synced, "newName": "Q1_",
        "files": [f"{JAVA_DIR}/AutoBlue.java", f"{JAVA_DIR}/DriveSubsystem.java"]})
    assert status == 200, payload
    auto = hub.read(f"{TEAMCODE}/Q1_AutoBlue.java")
    assert '@Autonomous(name = "Q1 Auto Blue")' in auto
    assert "public class Q1_AutoBlue" in auto
    assert "Q1_DriveSubsystem drive" in auto and "new Q1_DriveSubsystem()" in auto


def test_restore_collision_changes_nothing(client, hub, synced):
    files = ["blocks/BlueClose.blk", f"{JAVA_DIR}/AutoBlue.java"]
    assert client.post("/restore", {"commitHash": synced, "newName": "R1", "files": files})[0] == 200
    snap = hub.snapshot()
    pushes_before = len([e for e in hub.adb_log() if e["args"][0] == "push"])
    status, payload = client.post("/restore", {"commitHash": synced, "newName": "R1", "files": files})
    assert status == 409 and payload["code"] == "name_collision"
    assert payload["collisions"] == ["R1_BlueClose.blk", "R1_AutoBlue.java"]
    assert hub.snapshot() == snap
    assert len([e for e in hub.adb_log() if e["args"][0] == "push"]) == pushes_before


def test_restore_partial_collision_pushes_nothing(client, hub, synced):
    hub.put("/sdcard/FIRST/blocks/R2_RedFar.blk", "<xml>existing</xml>")
    snap = hub.snapshot()
    status, payload = client.post("/restore", {
        "commitHash": synced, "newName": "R2",
        "files": ["blocks/BlueClose.blk", "blocks/RedFar.blk"]})
    assert status == 409 and payload["collisions"] == ["R2_RedFar.blk"]
    assert hub.snapshot() == snap


@pytest.mark.parametrize("files", [
    [], None, "blocks/BlueClose.blk", ["README.md"], ["blocks/Nope.blk"], ["../blocks/BlueClose.blk"],
    ["java/src/org/firstinspires/ftc/teamcode/AutoBlue.java", "backups/x"],
])
def test_restore_rejects_files_outside_scope(client, hub, synced, files):
    snap = hub.snapshot()
    status, payload = client.post("/restore", {"commitHash": synced, "newName": "R", "files": files})
    assert status == 400 and payload["code"] == "bad_request"
    assert hub.snapshot() == snap


@pytest.mark.parametrize("name", [None, "1abc", "Re-stored", "A" * 31, "_x"])
def test_restore_rejects_bad_prefix(client, synced, name):
    status, payload = client.post("/restore", {"commitHash": synced, "newName": name, "files": ["blocks/BlueClose.blk"]})
    assert status == 400 and payload["code"] == "bad_request"


@pytest.mark.parametrize("h", ["deadbeef", "--output=x", "HEAD", "ABCD"])
def test_restore_unknown_commit(client, synced, h):
    status, payload = client.post("/restore", {"commitHash": h, "newName": "R", "files": ["blocks/BlueClose.blk"]})
    assert status == 404 and payload["code"] == "unknown_commit"


def test_restore_push_failure_reports_what_landed(client, hub, synced):
    hub.set(fail_push_nth=2)
    status, payload = client.post("/restore", {
        "commitHash": synced, "newName": "R3",
        "files": ["blocks/BlueClose.blk", "blocks/RedFar.blk", f"{JAVA_DIR}/TeleMain.java"]})
    assert status == 502 and payload["code"] == "push_failed"
    assert payload["restoredFiles"] == ["R3_BlueClose.blk"]
    assert "Permission denied" in payload["error"]


def test_restore_creates_missing_package_folder(client, hub, robot_repo, synced):
    sub = "/sdcard/FIRST/java/src/org/firstinspires/ftc/teamcode/subsystems"
    hub.put(f"{sub}/Lift.java", "package org.firstinspires.ftc.teamcode.subsystems;\npublic class Lift {}\n")
    commit = client.sync(note="add lift")[1]["commitHash"]
    hub.remove(f"{sub}/Lift.java")
    hub.path(sub).rmdir()
    status, payload = client.post("/restore", {
        "commitHash": commit, "newName": "R4", "files": [f"{JAVA_DIR}/subsystems/Lift.java"]})
    assert status == 200, payload
    assert "public class R4_Lift" in hub.read(f"{sub}/R4_Lift.java")


def test_restore_legacy_src_layout(client, hub, robot_repo):
    legacy = robot_repo / "src" / "src" / "org" / "firstinspires" / "ftc" / "teamcode"
    legacy.mkdir(parents=True)
    (legacy / "OldAuto.java").write_text("package org.firstinspires.ftc.teamcode;\npublic class OldAuto {}\n")
    git(robot_repo, "add", "src")
    git(robot_repo, "commit", "-q", "-m", "old layout")
    commit = git(robot_repo, "rev-parse", "--short", "HEAD")
    status, payload = client.get(f"/commits/{commit}/files")
    assert payload["files"] == [{"path": "src/src/org/firstinspires/ftc/teamcode/OldAuto.java", "kind": "java"}]
    status, payload = client.post("/restore", {
        "commitHash": commit, "newName": "R5", "files": ["src/src/org/firstinspires/ftc/teamcode/OldAuto.java"]})
    assert status == 200, payload
    assert "public class R5_OldAuto" in hub.read(f"{TEAMCODE}/R5_OldAuto.java")


def test_restore_hub_down(client, hub, synced):
    hub.down()
    status, payload = client.post("/restore", {"commitHash": synced, "newName": "R6", "files": ["blocks/BlueClose.blk"]})
    assert status == 502 and payload["code"] == "hub_unreachable"


def test_restore_with_auto_wifi(client, hub, synced):
    hub.down()
    status, payload = client.post("/restore", {
        "commitHash": synced, "newName": "R7", "files": ["blocks/BlueClose.blk"], "autoWifi": True})
    assert status == 200, payload
    assert hub.wifi_log() == [expected_wifi(hub.hub_ssid)]


def test_restore_binary_safe(client, hub, robot_repo):
    data = bytes(range(256)) * 4
    hub.put("/sdcard/FIRST/blocks/Bin.blk", data)
    commit = client.sync(note="binary")[1]["commitHash"]
    assert client.post("/restore", {"commitHash": commit, "newName": "B", "files": ["blocks/Bin.blk"]})[0] == 200
    assert hub.path("/sdcard/FIRST/blocks/B_Bin.blk").read_bytes() == data


# ---- subprocess smoke: the real entry point serves requests ----------------------------

def test_main_entry_point_serves(tmp_path, make_config):
    import http.client
    import json
    import queue
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps(make_config(helper_port=port)))
    proc = subprocess.Popen([sys.executable, str(Path(lh.__file__)), "--config", str(cfg_path)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    lines: queue.Queue = queue.Queue()
    threading.Thread(target=lambda: [lines.put(l) for l in proc.stderr], daemon=True).start()
    try:
        seen = []
        deadline = time.time() + 60
        while not any("listening on" in l for l in seen):
            assert time.time() < deadline and proc.poll() is None, "helper did not start: " + "".join(seen)
            try:
                seen.append(lines.get(timeout=1))
            except queue.Empty:
                pass
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        conn.request("GET", "/status")
        resp = conn.getresponse()
        assert resp.status == 200
        assert json.loads(resp.read())["helper"] == "online"
    finally:
        proc.terminate()
        proc.wait(10)


def test_restore_collision_is_case_insensitive(client, hub, synced):
    hub.put("/sdcard/FIRST/blocks/test_BlueClose.blk", "<xml>older restore</xml>")
    snap = hub.snapshot()
    status, payload = client.post("/restore", {"commitHash": synced, "newName": "Test", "files": ["blocks/BlueClose.blk"]})
    assert status == 409 and payload["collisions"] == ["Test_BlueClose.blk"]
    assert hub.snapshot() == snap


def test_restore_keeps_hardware_names(client, hub, robot_repo):
    hub.put(f"{TEAMCODE}/Lift.java", 'package org.firstinspires.ftc.teamcode;\n'
            'public class Lift { Lift(com.qualcomm.robotcore.hardware.HardwareMap hw) {'
            ' hw.get(com.qualcomm.robotcore.hardware.DcMotor.class, "Lift"); } }\n')
    commit = client.sync(note="lift")[1]["commitHash"]
    status, _ = client.post("/restore", {"commitHash": commit, "newName": "R8", "files": [f"{JAVA_DIR}/Lift.java"]})
    assert status == 200
    text = hub.read(f"{TEAMCODE}/R8_Lift.java")
    assert "public class R8_Lift" in text and '"Lift"' in text


def test_empty_ssid_falls_back_to_config(client, hub):
    seed(hub)
    hub.down()
    status, payload = client.sync(autoWifi=True, hubSsid="")
    assert status == 200, payload
    assert hub.wifi_log() == [expected_wifi(hub.hub_ssid)]


def test_negative_content_length_rejected(client):
    import http.client
    import json
    conn = http.client.HTTPConnection("127.0.0.1", client.port, timeout=10)
    conn.putrequest("POST", "/sync")
    conn.putheader("X-FTC-Token", TOKEN)
    conn.putheader("Content-Length", "-1")
    conn.endheaders()
    resp = conn.getresponse()
    assert resp.status == 400 and json.loads(resp.read())["code"] == "bad_request"


def test_relative_backups_dir_is_under_tool_root(make_config, tmp_path):
    tool = tmp_path / "toolroot"
    tool.mkdir()
    cfg = lh.build_config(make_config(backups_dir="mybackups"), tool_root=tool)
    assert cfg["backups_dir"] == tool / "mybackups"


def test_wifi_switch_failure_reported_at_once(start_helper, hub):
    client, _ = start_helper(hub_poll_tries=50, hub_poll_interval_s=0.2)
    hub.down()
    hub.set(wifi_fail=True)
    t0 = time.time()
    status, payload = client.sync(autoWifi=True)
    assert status == 502 and "Could not switch Wi-Fi" in payload["error"]
    assert time.time() - t0 < 5


# ---- real-Hub layout (from the first real-Hub session) ----------------------

def seed_real_layout(hub):
    """What a real Hub keeps beside the programs."""
    hub.put("/sdcard/FIRST/blocks/HelloMotor.blk", "<xml>hello</xml>")
    hub.put("/sdcard/FIRST/blocks/HelloMotor.js", "function runOpMode() {}\n")
    hub.put("/sdcard/FIRST/blocks/clipboard.xml", "<xml/>")
    hub.put("/sdcard/FIRST/blocks/projectslock/lock", "x")
    hub.put(f"{TEAMCODE}/AutoBlue.java", AUTO_BLUE)
    hub.put("/sdcard/FIRST/java/src/1234.mtpmgr.tmp", "")
    hub.put("/sdcard/FIRST/java/src/jars/5678.mtpmgr.tmp", "")
    hub.put("/sdcard/FIRST/java/build/out.dex", b"\0dex")
    hub.put("/sdcard/FIRST/java/lib/big.jar", b"\0jar")
    hub.put("/sdcard/FIRST/java/srcBackups/OnBot-build-1.zip", b"\0zip")
    hub.put("/sdcard/FIRST/java/status/state", "ok")


def test_sync_commits_only_programs_from_real_layout(client, hub, robot_repo):
    seed_real_layout(hub)
    status, payload = client.sync()
    assert status == 200, payload
    assert payload["filesTransferred"] == 3
    assert sorted(t for t in tracked(robot_repo) if t != "README.md") == [
        "blocks/HelloMotor.blk", "blocks/HelloMotor.js", f"{JAVA_DIR}/AutoBlue.java"]


def test_sync_drops_java_extras_committed_before(client, hub, robot_repo):
    (robot_repo / "java" / "build").mkdir(parents=True)
    (robot_repo / "java" / "build" / "out.dex").write_bytes(b"old")
    (robot_repo / "blocks").mkdir()
    (robot_repo / "blocks" / "clipboard.xml").write_text("<xml/>")
    git(robot_repo, "add", "-A")
    git(robot_repo, "commit", "-q", "-m", "older sync pulled all of java/")
    seed_real_layout(hub)
    assert client.sync()[0] == 200
    files = tracked(robot_repo)
    assert "java/build/out.dex" not in files and "blocks/clipboard.xml" not in files


def test_restore_blk_brings_its_js(client, hub, robot_repo):
    seed_real_layout(hub)
    commit = client.sync()[1]["commitHash"]
    files = [f["path"] for f in client.get(f"/commits/{commit}/files")[1]["files"]]
    assert "blocks/HelloMotor.js" not in files  # listed as one program, by its .blk
    status, payload = client.post("/restore", {
        "commitHash": commit, "newName": "R1", "files": ["blocks/HelloMotor.blk"]})
    assert status == 200, payload
    assert payload["restoredFiles"] == ["R1_HelloMotor.blk", "R1_HelloMotor.js"]
    assert hub.read("/sdcard/FIRST/blocks/R1_HelloMotor.js") == "function runOpMode() {}\n"


def test_restore_js_collision_changes_nothing(client, hub, robot_repo):
    seed_real_layout(hub)
    commit = client.sync()[1]["commitHash"]
    hub.put("/sdcard/FIRST/blocks/R1_HelloMotor.js", "existing")
    snap = hub.snapshot()
    status, payload = client.post("/restore", {
        "commitHash": commit, "newName": "R1", "files": ["blocks/HelloMotor.blk"]})
    assert status == 409 and payload["collisions"] == ["R1_HelloMotor.js"]
    assert hub.snapshot() == snap


def test_restore_blk_without_js_still_works(client, hub, synced):
    status, payload = client.post("/restore", {
        "commitHash": synced, "newName": "R1", "files": ["blocks/RedFar.blk"]})
    assert status == 200 and payload["restoredFiles"] == ["R1_RedFar.blk"]


# ---- stale adb link ("device offline") ------------------------------------------

def test_stale_adb_link_is_reconnected(client, hub, robot_repo):
    seed(hub)
    hub.set(offline=True)
    status, payload = client.sync()
    assert status == 200, payload
    args = [e["args"][0] for e in hub.adb_log()]
    assert args[:5] == ["connect", "get-state", "disconnect", "connect", "get-state"]


def test_stale_adb_server_is_restarted(client, hub, robot_repo):
    seed(hub)
    hub.set(offline_server=True)
    status, payload = client.sync()
    assert status == 200, payload
    args = [e["args"][0] for e in hub.adb_log()]
    assert args[:8] == ["connect", "get-state", "disconnect", "connect", "get-state",
                        "kill-server", "start-server", "connect"]


def test_hub_stuck_offline_reported(client, hub, robot_repo):
    seed(hub)
    hub.set(offline_sticky=True)
    before = head(robot_repo)
    status, payload = client.sync()
    assert status == 502 and payload["code"] == "hub_stuck"
    assert "Turn the Hub off and on" in payload["error"]
    assert "Your code on the Hub is safe" in payload["error"]
    assert head(robot_repo) == before
    assert not any(e["args"][0] == "pull" for e in hub.adb_log())


# ---- one Blocks program per sync ----------------------------------------------

def test_sync_one_blocks_program_and_all_java(client, hub, robot_repo):
    seed_real_layout(hub)
    hub.put("/sdcard/FIRST/blocks/LogGamepad.blk", "<xml>log</xml>")
    hub.put("/sdcard/FIRST/blocks/LogGamepad.js", "// log")
    status, payload = client.sync(note="Tuned", blocksPrograms=["LogGamepad"])
    assert status == 200, payload
    assert payload["commitMessage"].startswith("LogGamepad: Tuned - ")
    assert payload["blocksPrograms"] == ["LogGamepad"]
    files = [t for t in tracked(robot_repo) if t != "README.md"]
    assert files == ["blocks/LogGamepad.blk", "blocks/LogGamepad.js", f"{JAVA_DIR}/AutoBlue.java"]


def test_sync_leaves_other_blocks_programs_as_committed(client, hub, robot_repo):
    seed_real_layout(hub)
    assert client.sync(blocksPrograms=["HelloMotor"])[0] == 200
    hub.put("/sdcard/FIRST/blocks/HelloMotor.blk", "<xml>changed but not open</xml>")
    hub.put("/sdcard/FIRST/blocks/Other.blk", "<xml>other</xml>")
    hub.put(f"{TEAMCODE}/AutoBlue.java", AUTO_BLUE + "// edit\n")
    status, payload = client.sync(note="Java fix", blocksPrograms=[])
    assert status == 200 and payload["commitMessage"].startswith("Java: Java fix")
    assert git(robot_repo, "show", "HEAD:blocks/HelloMotor.blk") == "<xml>hello</xml>"
    assert "blocks/Other.blk" not in tracked(robot_repo)
    changed = git(robot_repo, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert changed == [f"{JAVA_DIR}/AutoBlue.java"]


def test_sync_program_not_on_hub(client, hub, robot_repo):
    seed_real_layout(hub)
    before = head(robot_repo)
    status, payload = client.sync(blocksPrograms=["NeverSaved"])
    assert status == 404 and payload["code"] == "program_not_found"
    assert "NeverSaved" in payload["error"]
    assert head(robot_repo) == before


def test_sync_bad_blocks_programs(client, hub):
    for bad in ("HelloMotor", ["../x"], [""]):
        status, payload = client.sync(blocksPrograms=bad)
        assert status == 400 and payload["code"] == "bad_request"


def test_commits_carry_time(client, hub, robot_repo):
    seed(hub)
    client.sync()
    commits = client.get("/commits")[1]["commits"]
    assert all(isinstance(c["time"], int) for c in commits)
    assert abs(commits[0]["time"] - time.time()) < 120


# ---- hub status ------------------------------------------------------------------

def test_hub_status_tracks_backup(client, hub, robot_repo):
    seed_real_layout(hub)
    status, payload = client.post("/hub-status", {"blocksProgram": "HelloMotor"})
    assert status == 200, payload
    assert payload["blocks"] == {"name": "HelloMotor", "onHub": True, "matchesBackup": False, "lastBackup": None}
    assert payload["java"]["matchesBackup"] is False and payload["java"]["lastBackup"] is None

    commit = client.sync(blocksPrograms=["HelloMotor"])[1]["commitHash"]
    payload = client.post("/hub-status", {"blocksProgram": "HelloMotor"})[1]
    assert payload["blocks"]["matchesBackup"] is True
    assert payload["blocks"]["lastBackup"]["hash"] == commit
    assert isinstance(payload["blocks"]["lastBackup"]["time"], int)
    assert payload["java"]["matchesBackup"] is True

    hub.put("/sdcard/FIRST/blocks/HelloMotor.js", "// regenerated after a save")
    hub.put(f"{TEAMCODE}/New.java", "class New {}")
    payload = client.post("/hub-status", {"blocksProgram": "HelloMotor"})[1]
    assert payload["blocks"]["matchesBackup"] is False
    assert payload["java"]["matchesBackup"] is False


def test_hub_status_counts_backups_not_on_github(client, hub, robot_repo, tmp_path):
    seed_real_layout(hub)
    assert client.post("/hub-status", {})[1]["github"] == {"unpushed": 0}
    client.sync(blocksPrograms=[])
    assert client.post("/hub-status", {})[1]["github"] == {"unpushed": 1}
    client.sync(blocksPrograms=[], push=True)
    assert client.post("/hub-status", {})[1]["github"] == {"unpushed": 0}
    git(robot_repo, "remote", "remove", "origin")
    assert client.post("/hub-status", {})[1]["github"] == {"unpushed": None}


def test_hub_status_ignores_skipped_files_and_crlf(client, hub, robot_repo):
    seed_real_layout(hub)
    client.sync(blocksPrograms=[])
    hub.put("/sdcard/FIRST/java/src/9999.mtpmgr.tmp", "")
    hub.put("/sdcard/FIRST/java/build/new.dex", b"x")
    payload = client.post("/hub-status", {})[1]
    assert payload["blocks"] is None
    assert payload["java"]["matchesBackup"] is True
    git(robot_repo, "config", "core.autocrlf", "input")
    hub.put(f"{TEAMCODE}/Crlf.java", "class Crlf {}\r\n")
    client.sync(blocksPrograms=[])
    assert client.post("/hub-status", {})[1]["java"]["matchesBackup"] is True


def test_hub_status_program_missing(client, hub, robot_repo):
    seed_real_layout(hub)
    payload = client.post("/hub-status", {"blocksProgram": "Gone"})[1]
    assert payload["blocks"]["onHub"] is False and payload["blocks"]["matchesBackup"] is False


def test_hub_status_needs_token_and_leaves_no_trace(client, hub, robot_repo):
    seed(hub)
    assert client.post("/hub-status", {}, token="wrong")[0] == 401
    client.post("/hub-status", {})
    status = client.get("/status")[1]
    assert status["lastOperation"] is None and status["busy"] is False


# ---- restore with the original names --------------------------------------------

def test_restore_keeping_names_onto_empty_hub(client, hub, robot_repo):
    seed_real_layout(hub)
    commit = client.sync()[1]["commitHash"]
    for f in hub.files():
        hub.remove("/sdcard/FIRST/" + f)
    status, payload = client.post("/restore", {
        "commitHash": commit, "newName": "",
        "files": ["blocks/HelloMotor.blk", f"{JAVA_DIR}/AutoBlue.java"]})
    assert status == 200, payload
    assert payload["restoredFiles"] == ["HelloMotor.blk", "HelloMotor.js", "AutoBlue.java"]
    assert payload["javaRenamed"] == []
    assert hub.read(f"{TEAMCODE}/AutoBlue.java") == AUTO_BLUE


def test_restore_keeping_names_never_overwrites(client, hub, robot_repo):
    seed_real_layout(hub)
    commit = client.sync()[1]["commitHash"]
    snap = hub.snapshot()
    status, payload = client.post("/restore", {
        "commitHash": commit, "newName": "", "files": ["blocks/HelloMotor.blk"]})
    assert status == 409 and payload["collisions"] == ["HelloMotor.blk", "HelloMotor.js"]
    assert "use a name prefix instead" in payload["error"]
    assert hub.snapshot() == snap


# ---- live progress (the popup's Wi-Fi switching status) -------------------------------

def _record_steps(helper) -> list:
    seen = []
    real = helper.step

    def step(name):
        real(name)
        seen.append(helper.progress())
    helper.step = step
    return seen


def test_progress_steps_for_sync_with_wifi_push(start_helper, hub):
    client, helper = start_helper()
    seen = _record_steps(helper)
    seed(hub)
    status, _ = client.sync(autoWifi=True, push=True, internetSsid="PitHotspot")
    assert status == 200
    plan = ["copying", "saving", "joining_internet_wifi", "pushing", "back_to_robot_wifi"]
    assert [p["step"] for p in seen] == plan
    assert all(p["steps"] == plan and p["kind"] == "sync" for p in seen)
    assert helper.progress() is None  # cleared when done
    assert client.get("/status")[1]["progress"] is None


def test_progress_adds_joining_robot_wifi_when_it_switches(start_helper, hub):
    client, helper = start_helper()
    seen = _record_steps(helper)
    seed(hub)
    hub.down()
    status, _ = client.sync(autoWifi=True)
    assert status == 200
    assert seen[-1]["steps"] == ["joining_robot_wifi", "copying", "saving"]


def test_progress_steps_for_pull(start_helper, hub):
    client, helper = start_helper()
    seen = _record_steps(helper)
    status, _ = client.post("/pull", {"autoWifi": True, "internetSsid": "PitHotspot"})
    assert status == 200
    assert [p["step"] for p in seen] == ["joining_internet_wifi", "getting_changes", "back_to_robot_wifi"]
    seen.clear()
    status, _ = client.post("/pull", {"autoWifi": False})
    assert [p["steps"] for p in seen] == [["getting_changes"]]


def test_status_shows_progress_while_switching(start_helper, hub):
    client, _ = start_helper()
    hub.set(wifi_delay_s=1.5)
    result = {}
    t = threading.Thread(target=lambda: result.update(
        r=client.post("/pull", {"autoWifi": True, "internetSsid": "PitHotspot"})))
    t.start()
    deadline = time.time() + 10
    progress = None
    while time.time() < deadline and not (progress and progress["step"]):
        progress = client.get("/status")[1]["progress"]
        time.sleep(0.05)
    t.join(30)
    assert progress == {"kind": "pull", "step": "joining_internet_wifi",
                        "steps": ["joining_internet_wifi", "getting_changes", "back_to_robot_wifi"]}
    assert result["r"][0] == 200
