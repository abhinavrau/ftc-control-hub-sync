"""Run scripts/hub_smoke.py end to end against the fake Hub.

This proves the real-Hub script works before a Hub is on hand, and that the
recordings it writes are in the shape test_recordings.py expects.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from conftest import ROOT
from test_recordings import check_dir


def run_smoke(hub, robot_repo, tmp_path, *extra):
    cmd = [sys.executable, str(ROOT / "scripts" / "hub_smoke.py"),
           "--robot-repo", str(robot_repo), "--adb", hub.adb_path,
           "--hub-host", "127.0.0.1", "--hub-http-port", str(hub.port),
           "--wifi-tool-dir", str(hub.bin),
           "--recordings-dir", str(tmp_path / "rec"), "--out-dir", str(tmp_path / "out"),
           "--yes", *extra]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=300)


def test_hub_smoke_full_session(hub, robot_repo, tmp_path):
    hub.put("/sdcard/FIRST/blocks/TeamAuto.blk", "<xml>team</xml>")
    before = hub.files()
    proc = run_smoke(hub, robot_repo, tmp_path, "--wifi", "--hub-ssid", hub.hub_ssid,
                     "--internet-ssid", "PitHotspot")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "[FAIL]" not in proc.stdout
    assert "second restore gives 409 name_collision" in proc.stdout
    # Safety backup taken, recordings written, Hub left as it was.
    backups = [p for p in (tmp_path / "out").iterdir() if p.is_dir()]
    assert (backups[0] / "FIRST" / "blocks" / "TeamAuto.blk").exists()
    assert (tmp_path / "rec" / "layout.txt").exists()
    assert hub.files() == before  # every ZZTest_ file was cleaned up
    assert check_dir(hub, tmp_path / "rec", tmp_path) == 9


def test_hub_smoke_keep_then_cleanup(hub, robot_repo, tmp_path):
    proc = run_smoke(hub, robot_repo, tmp_path, "--keep-restored")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert any("ZZTest_R" in f for f in hub.files())
    proc = run_smoke(hub, robot_repo, tmp_path, "--cleanup-only")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert not any("ZZTest" in f for f in hub.files())


def test_hub_smoke_stops_when_hub_missing(hub, robot_repo, tmp_path):
    hub.down()
    proc = run_smoke(hub, robot_repo, tmp_path)
    assert proc.returncode == 1
    assert "Stopped before touching the Hub" in proc.stdout
