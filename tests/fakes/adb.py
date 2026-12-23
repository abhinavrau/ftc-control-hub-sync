"""Fake adb for tests. Plays a Control Hub whose /sdcard is a temp folder.

The wrapper script that FakeHub writes sets FAKE_HUB_STATE to the fake Hub's
state folder, which holds:
  sdcard/        stands in for the Hub's /sdcard
  control.json   hub_up flag and fault switches, written by the test
  adb.log        one JSON line per call, for assertions

Output lines follow real adb 1.0.41. tests/recordings/ holds output from a
real Hub, and test_recordings.py checks this fake against it.

Fault switches in control.json:
  delay_s        sleep this long before every command (409 test)
  fail_pull      list of folder names ("blocks", "src") whose pull fails
  drop_mid_pull  copy one file, then fail the pull as if the link dropped
  fail_push_nth  fail the Nth push (1-based) since the test set it
  offline        the stale link a real Hub leaves after Wi-Fi drops: connect
                 still says "already connected", get-state and device commands
                 fail with "device offline", and disconnect clears it
  offline_server like offline, but only restarting the adb server (kill-server)
                 clears it: the laptop's adb server held on to the dead link
  offline_sticky like offline, but nothing clears it: the Hub's side is stuck
                 until it is turned off and on
"""
import json
import os
import shlex
import shutil
import sys
import time
from pathlib import Path

STATE = Path(os.environ["FAKE_HUB_STATE"])
SDCARD = STATE / "sdcard"
CONTROL = STATE / "control.json"


FAKE_SERIAL = "fakehub00000001"


def load() -> dict:
    for _ in range(100):  # retry while another process is replacing the file
        try:
            return json.loads(CONTROL.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            time.sleep(0.01)
    return {}


def save(ctrl: dict) -> None:
    tmp = CONTROL.with_suffix(".tmp-adb")
    tmp.write_text(json.dumps(ctrl), encoding="utf-8")
    for _ in range(100):  # Windows refuses to replace a file another process has open
        try:
            os.replace(tmp, CONTROL)
            return
        except PermissionError:
            time.sleep(0.01)
    os.replace(tmp, CONTROL)


def remote(path: str) -> Path:
    path = path.rstrip("/") or "/"
    if not (path == "/sdcard" or path.startswith("/sdcard/")):
        raise SystemExit(f"fake adb only knows /sdcard, got {path}")
    return SDCARD / path[len("/sdcard"):].lstrip("/")


def out(msg: str) -> None:
    print(msg)


def err(msg: str) -> None:
    print(msg, file=sys.stderr)


def is_offline(ctrl) -> bool:
    return bool(ctrl.get("offline") or ctrl.get("offline_server") or ctrl.get("offline_sticky"))


def cmd_connect(args, ctrl) -> int:
    target = args[0] if args else ""
    if is_offline(ctrl):
        out(f"already connected to {target}")
        return 0
    if ctrl.get("hub_up"):
        out(f"connected to {target}")
        return 0
    out(f"failed to connect to '{target}': Connection refused")
    return 1


def cmd_pull(args, ctrl) -> int:
    src, dest = args[0], Path(args[1])
    src_path = remote(src)
    if not src_path.exists():
        err(f"adb: error: remote object '{src}' does not exist")  # as recorded from a real Hub
        return 1
    name = src_path.name
    if name in ctrl.get("fail_pull", []):
        err(f"adb: error: failed to copy '{src}' to '{dest}': remote read failed: Input/output error")
        return 1
    target = dest / name if dest.is_dir() else dest
    if src_path.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_path, target)
        out(f"{src}: 1 file pulled, 0 skipped.")
        return 0
    if ctrl.get("drop_mid_pull"):
        target.mkdir(parents=True, exist_ok=True)
        first = next((p for p in sorted(src_path.rglob("*")) if p.is_file()), None)
        if first:
            dst = target / first.relative_to(src_path)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(first, dst)
        err("adb: error: failed to read copy response: connection reset")
        return 1
    shutil.copytree(src_path, target, dirs_exist_ok=True)
    n = sum(1 for p in src_path.rglob("*") if p.is_file())
    out(f"{src}/: {n} file{'s' if n != 1 else ''} pulled, 0 skipped.")
    return 0


def cmd_push(args, ctrl) -> int:
    local, dest = Path(args[0]), args[1]
    ctrl["push_count"] = ctrl.get("push_count", 0) + 1
    save(ctrl)
    if not local.exists():
        err(f"adb: error: cannot stat '{local}': No such file or directory")
        return 1
    if ctrl.get("fail_push_nth") == ctrl["push_count"]:
        err(f"adb: error: failed to copy '{local}' to '{dest}': remote couldn't create file: Permission denied")
        return 1
    target = remote(dest)
    if dest.endswith("/") or target.is_dir():
        target = target / local.name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(local, target)
    out(f"{local}: 1 file pushed, 0 skipped.")
    return 0


def cmd_shell(args, ctrl) -> int:
    # adb joins the arguments and the Hub's shell splits them again.
    argv = shlex.split(" ".join(args))
    if not argv:
        return 0
    prog, rest = argv[0], argv[1:]
    if prog == "ls":
        flags = "".join(a[1:] for a in rest if a.startswith("-"))
        paths = [a for a in rest if not a.startswith("-")] or ["/sdcard"]
        rc = 0
        for p in paths:
            rp = remote(p)
            if not rp.exists():
                err(f"ls: {p}: No such file or directory")
                rc = 1
            elif rp.is_dir() and "R" in flags:
                for d in [rp] + sorted(x for x in rp.rglob("*") if x.is_dir()):
                    out(f"/sdcard/{d.relative_to(SDCARD).as_posix()}:")
                    for child in sorted(d.iterdir()):
                        out(child.name)
                    out("")
            elif rp.is_dir():
                for child in sorted(rp.iterdir()):
                    out(child.name)
            else:
                out(p)
        return rc
    if prog == "getprop":
        if rest == ["ro.serialno"]:
            out(ctrl.get("serial", FAKE_SERIAL))
        return 0
    if prog == "cat":
        rc = 0
        for p in rest:
            rp = remote(p)
            if rp.is_file():
                sys.stdout.write(rp.read_text(encoding="utf-8"))
            else:
                err(f"cat: {p}: No such file or directory")
                rc = 1
        return rc
    if prog == "rmdir":
        for p in rest:
            rp = remote(p)
            if rp.is_dir():
                rp.rmdir()
        return 0
    if prog == "mkdir":
        for p in (a for a in rest if not a.startswith("-")):
            remote(p).mkdir(parents=True, exist_ok=True)
        return 0
    if prog == "rm":
        for p in (a for a in rest if not a.startswith("-")):
            rp = remote(p)
            if rp.is_file():
                rp.unlink()
        return 0
    err(f"/system/bin/sh: {prog}: inaccessible or not found")
    return 127


def main() -> int:
    args = sys.argv[1:]
    device = None
    if len(args) >= 2 and args[0] == "-s":
        device, args = args[1], args[2:]
    ctrl = load()
    with open(STATE / "adb.log", "a", encoding="utf-8") as f:
        f.write(json.dumps({"device": device, "args": args}) + "\n")
    if ctrl.get("delay_s"):
        time.sleep(float(ctrl["delay_s"]))
    if not args:
        err("adb: no command")
        return 1
    cmd, rest = args[0], args[1:]
    if cmd == "version":
        out("Android Debug Bridge version 1.0.41 (fake)")
        return 0
    if cmd == "connect":
        return cmd_connect(rest, ctrl)
    if cmd in ("kill-server", "start-server"):
        if cmd == "kill-server" and ctrl.get("offline_server"):
            ctrl["offline_server"] = False
            save(ctrl)
        return 0
    if cmd == "disconnect":
        if ctrl.get("offline"):
            ctrl["offline"] = False
            save(ctrl)
        out(f"disconnected {rest[0] if rest else 'everything'}")
        return 0
    if is_offline(ctrl):
        err("error: device offline" if cmd == "get-state" else "adb: error: failed to get feature set: device offline")
        return 1
    if not ctrl.get("hub_up"):
        err(f"adb: device '{device or 'unknown'}' not found")
        return 1
    if cmd == "get-state":
        out("device")
        return 0
    handlers = {"pull": cmd_pull, "push": cmd_push, "shell": cmd_shell}
    if cmd not in handlers:
        err(f"adb: unknown command {cmd}")
        return 1
    return handlers[cmd](rest, ctrl)


if __name__ == "__main__":
    sys.exit(main())
