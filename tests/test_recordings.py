"""Keep the fake adb honest: compare it with output recorded from a real Hub.

scripts/hub_smoke.py writes tests/recordings/<kind>.json during a real-Hub
session. For each recording, this replays the same kind of command against the
fake adb and checks the parts the helper relies on (exit code and the key
phrase it looks for). Until the first real-Hub session there are no
recordings, and these tests skip.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

RECORDINGS = Path(__file__).resolve().parent / "recordings"


def signature(kind: str, rc: int, text: str) -> tuple:
    if kind in ("connect", "connect_again"):
        return (rc, "connected to" in text)
    if kind == "pull_dir":
        return (rc, bool(re.search(r"\d+ files? pulled", text)))
    if kind == "push_file":
        return (rc, bool(re.search(r"1 file pushed", text)))
    if kind == "pull_missing":
        return (rc != 0, "does not exist" in text)
    if kind == "ls_missing":
        return (rc != 0, "No such file" in text)
    if kind == "get_state":
        return (rc, text.strip())
    if kind == "version":
        return (rc, "Android Debug Bridge" in text)
    return (rc,)


def replay_on_fake(hub, kind: str, tmp: Path) -> tuple[int, str]:
    hub.put("/sdcard/FIRST/blocks/Sample.blk", "<xml/>")
    local = tmp / "ZZTest_Record.blk"
    local.write_text("<xml/>")
    (tmp / "pull").mkdir(exist_ok=True)
    argv = {
        "version": ["version"],
        "connect": ["connect", "127.0.0.1:5555"],
        "connect_again": ["connect", "127.0.0.1:5555"],
        "get_state": ["-s", "x", "get-state"],
        "pull_dir": ["-s", "x", "pull", "/sdcard/FIRST/blocks", str(tmp / "pull")],
        "pull_missing": ["-s", "x", "pull", "/sdcard/FIRST/ZZTest_missing", str(tmp / "pull")],
        "push_file": ["-s", "x", "push", str(local), "/sdcard/FIRST/blocks/ZZTest_Record.blk"],
        "ls_dir": ["-s", "x", "shell", "ls", "-1", "/sdcard/FIRST/blocks"],
        "ls_missing": ["-s", "x", "shell", "ls", "-1", "/sdcard/FIRST/ZZTest_missing"],
        "mkdir": ["-s", "x", "shell", "mkdir", "-p", "/sdcard/FIRST/java/src/zz"],
    }[kind]
    proc = subprocess.run([hub.adb_path, *argv], capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


def check_dir(hub, rec_dir: Path, tmp: Path) -> int:
    files = sorted(rec_dir.glob("*.json"))
    for f in files:
        rec = json.loads(f.read_text(encoding="utf-8"))
        kind = rec["kind"]
        real = signature(kind, rec["returncode"], rec["stdout"] + "\n" + rec["stderr"])
        rc, text = replay_on_fake(hub, kind, tmp)
        fake = signature(kind, rc, text)
        assert fake == real, f"{kind}: fake adb {fake} != real Hub {real}\nreal: {rec}\nfake: {text}"
    return len(files)


def test_fake_adb_matches_recordings(hub, tmp_path):
    if not any(RECORDINGS.glob("*.json")):
        pytest.skip("no real-Hub recordings yet; run scripts/hub_smoke.py with a Control Hub")
    check_dir(hub, RECORDINGS, tmp_path)
