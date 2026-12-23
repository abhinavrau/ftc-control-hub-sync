#!/usr/bin/env python3
"""Real-Hub smoke session (testing strategy: "Real-Hub session", automated part).

Run this with the laptop on the Control Hub's Wi-Fi and a THROWAWAY robot repo,
never the team's real one:

    python3 scripts/hub_smoke.py --robot-repo ~/zz-throwaway-robot

What it does, in order:
  0. Checks adb can reach the Hub.
  1. Copies the Hub's whole /sdcard/FIRST to hub-backups/<time>/ first.
  2. Records the output and exit codes of every adb command the helper uses
     into tests/recordings/ (commit them; test_recordings.py checks the fake
     adb against them).
  3. Lists /sdcard/FIRST/blocks and /sdcard/FIRST/java recursively into
     tests/recordings/layout.txt and answers the spec's two [Verify] items.
  4. Sync round trip with a ZZTest_Probe.blk (added, then deleted).
  5. Restore round trip with a ZZTest_ Java OpMode, including the 409 on a repeat.
  6. Optional (--wifi): Wi-Fi switch with auto_wifi on.
  7. Deletes every ZZTest_ file it created on the Hub.
Then it prints the checks only a person can do.

Every file this script creates on the Hub starts with ZZTest_.
"""
from __future__ import annotations

import argparse
import http.client
import json
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import local_helper as lh  # noqa: E402

TOOL_ROOT = HERE.parent
DEFAULT_RECORDINGS = TOOL_ROOT / "tests" / "recordings"
DEFAULT_OUT = TOOL_ROOT / "hub-backups"
TEAMCODE = "/sdcard/FIRST/java/src/org/firstinspires/ftc/teamcode"
PROBE_PKG_DIR = f"{TEAMCODE}/zztest_pkg"
PREFIX = "ZZTest_"

PROBE_OPMODE = """package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.eventloop.opmode.OpMode;
import com.qualcomm.robotcore.eventloop.opmode.TeleOp;

@TeleOp(name = "ZZTest Probe", group = "ZZTest")
public class ZZTest_ProbeOp extends OpMode {
    private ZZTest_ProbeHelper helper = new ZZTest_ProbeHelper();

    @Override
    public void init() {
        telemetry.addData("probe", helper.greeting());
    }

    @Override
    public void loop() {}
}
"""
PROBE_HELPER = """package org.firstinspires.ftc.teamcode;

public class ZZTest_ProbeHelper {
    public String greeting() {
        return "hello from ZZTest_ProbeHelper";
    }
}
"""
PROBE_BLK = '<xml xmlns="https://developers.google.com/blockly/xml"></xml>\n'
PROBE_JS = "// IDENTIFIERS_USED=\n\nfunction runOpMode() {\n}\n"
# What a real Hub keeps beside the programs (seen on the first real-Hub
# session). Sync skips these; anything else unexpected is reported.
KNOWN_BLOCKS_EXTRAS = {"clipboard.xml", "projectslock"}
KNOWN_JAVA_EXTRAS = {"build", "control", "lib", "srcBackups", "status", "templates"}


class Session:
    def __init__(self, args):
        self.args = args
        self.adb_path = args.adb
        self.target = f"{args.hub_host}:5555"
        self.results: list[tuple[str, bool, str]] = []
        self.created_on_hub: set[str] = set()
        self.recordings: Path = args.recordings_dir
        self.out: Path = args.out_dir

    # ---- output ---------------------------------------------------------

    def step(self, title: str) -> None:
        print(f"\n=== {title} ===", flush=True)

    def result(self, name: str, ok: bool, detail: str = "") -> bool:
        ok = bool(ok)
        self.results.append((name, ok, detail))
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}{': ' + detail if detail else ''}", flush=True)
        return ok

    # ---- adb ------------------------------------------------------------

    def adb(self, *args: str, device: bool = True, timeout: float = 120) -> tuple[int, str, str]:
        cmd = [self.adb_path] + (["-s", self.target] if device else []) + list(args)
        return lh.run_cmd(cmd, timeout=timeout)

    def shell(self, *argv: str) -> tuple[int, str, str]:
        return self.adb("shell", *(shlex.quote(a) for a in argv))

    def hub_push(self, remote: str, content: str) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / remote.rsplit("/", 1)[1]
            local.write_text(content, encoding="utf-8")
            rc, out, err = self.adb("push", str(local), remote)
            if rc != 0:
                raise RuntimeError(f"adb push {remote} failed: {out} {err}")
        self.created_on_hub.add(remote)

    def hub_exists(self, remote: str) -> bool:
        rc, _, _ = self.shell("ls", remote)
        return rc == 0

    # ---- steps ----------------------------------------------------------

    def preflight(self) -> bool:
        self.step("0. Preflight")
        rc, out, err = self.adb("version", device=False)
        first_line = (out or err).splitlines()[0] if (out or err) else ""
        if not self.result("adb installed", rc == 0, first_line):
            return False
        outcome, detail = lh.adb_connect(self.adb_path, self.target, 120,
                                         log=lambda m: print("    " + m, flush=True))
        if outcome == "offline":
            detail += " (turn the Hub off and on, rejoin its Wi-Fi, and run again)"
        return self.result("adb connect", outcome == "ok", detail.strip())

    def safety_backup(self) -> bool:
        self.step("1. Safety backup of /sdcard/FIRST")
        dest = self.out / lh.make_timestamp()
        dest.mkdir(parents=True)
        rc, out, err = self.adb("pull", "/sdcard/FIRST", str(dest))
        ok = rc == 0 and (dest / "FIRST").is_dir()
        if not ok:
            shutil.rmtree(dest, ignore_errors=True)
        return self.result("pulled /sdcard/FIRST", ok, str(dest) if ok else (out + err))

    def record(self) -> None:
        self.step("2. Record adb output into tests/recordings/")
        self.recordings.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix="ftc-record-"))
        rec_blk = "/sdcard/FIRST/blocks/ZZTest_Record.blk"
        local_blk = tmp / "ZZTest_Record.blk"
        local_blk.write_text(PROBE_BLK, encoding="utf-8")
        missing = "/sdcard/FIRST/ZZTest_missing"
        (tmp / "pull").mkdir()
        cases = [
            ("version", ["version"], False),
            ("connect", ["connect", self.target], False),
            ("connect_again", ["connect", self.target], False),
            ("get_state", ["get-state"], True),
            ("pull_dir", ["pull", "/sdcard/FIRST/blocks", str(tmp / "pull")], True),
            ("pull_missing", ["pull", missing, str(tmp / "pull")], True),
            ("push_file", ["push", str(local_blk), rec_blk], True),
            ("ls_dir", ["shell", "ls", "-1", "/sdcard/FIRST/blocks"], True),
            ("ls_missing", ["shell", "ls", "-1", missing], True),
            ("mkdir", ["shell", "mkdir", "-p", PROBE_PKG_DIR], True),
        ]
        self.created_on_hub.update({rec_blk, PROBE_PKG_DIR})
        for kind, argv, device in cases:
            rc, out, err = self.adb(*argv, device=device)
            data = {
                "kind": kind,
                "recordedAt": datetime.now().isoformat(timespec="seconds"),
                "argv": [a.replace(str(tmp), "<tmp>").replace(self.target, "<target>") for a in argv],
                "returncode": rc,
                "stdout": out.replace(str(tmp), "<tmp>"),
                "stderr": err.replace(str(tmp), "<tmp>"),
            }
            (self.recordings / f"{kind}.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            self.result(f"recorded {kind}", True, f"exit {rc}")
        shutil.rmtree(tmp, ignore_errors=True)
        print("  Commit tests/recordings/ so the fake adb is checked against these.")

    def layout(self) -> None:
        self.step("3. /sdcard/FIRST layout")
        rc, out, err = self.shell("ls", "-R", "/sdcard/FIRST/blocks", "/sdcard/FIRST/java")
        (self.recordings / "layout.txt").write_text(out + ("\n" + err if err else "") + "\n", encoding="utf-8")
        rc_b, blocks, _ = self.shell("ls", "-1", "/sdcard/FIRST/blocks")
        names = [n.strip() for n in blocks.splitlines() if n.strip()]
        others = [n for n in names if not n.endswith(lh.BLOCKS_KEEP_SUFFIXES) and n not in KNOWN_BLOCKS_EXTRAS]
        self.result("blocks/ holds only .blk, .js and known Hub files", not others,
                    "also found: " + ", ".join(others) if others else "")
        lonely = [n for n in names if n.endswith(".blk") and n[:-4] + ".js" not in names]
        if lonely:
            print("  note: no .js beside " + ", ".join(lonely))
        rc_j, java, _ = self.shell("ls", "-1", "/sdcard/FIRST/java")
        names = [n.strip() for n in java.splitlines() if n.strip()]
        self.result("java/ has src/", "src" in names)
        beside = [n for n in names if n != "src" and n not in KNOWN_JAVA_EXTRAS]
        self.result("java/ holds only src/ and known Hub folders", not beside,
                    "also found: " + ", ".join(beside) if beside else "")

    def start_helper(self, auto_wifi: bool = False):
        cfg = lh.build_config({
            "helper_token": secrets.token_hex(16),
            "code_repo_path": str(self.args.robot_repo),
            "backups_dir": tempfile.mkdtemp(prefix="ftc-smoke-backups-"),
            "hub_host": self.args.hub_host,
            "hub_http_port": self.args.hub_http_port,
            "wifi_tool_dir": self.args.wifi_tool_dir or "",
            "adb_path": self.adb_path,
            "auto_wifi": auto_wifi,
            "hub_ssid": self.args.hub_ssid or "",
            "internet_ssid": self.args.internet_ssid or "",
        })
        helper = lh.Helper(cfg, log=lambda m: print("    helper:", m))
        srv = lh.make_server(helper, port=0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv, cfg["helper_token"]

    def call(self, srv, token, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=300)
        headers = {"X-FTC-Token": token}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        conn.request(method, path, body=data, headers=headers)
        resp = conn.getresponse()
        payload = json.loads(resp.read() or b"null")
        conn.close()
        return resp.status, payload

    def git(self, *args) -> str:
        return subprocess.run(["git", *args], cwd=self.args.robot_repo,
                              capture_output=True, text=True).stdout.strip()

    def robot_git(self, robot: str | None, *args) -> str:
        """git in the Hub's robot folder (robots/<name>/), so paths are inside it."""
        folder = Path(self.args.robot_repo) / "robots" / (robot or "")
        if not robot or not folder.is_dir():
            return ""
        return subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True).stdout.strip()

    def sync_round_trip(self, srv, token) -> None:
        self.step("4. Sync round trip")
        probe = "/sdcard/FIRST/blocks/ZZTest_Probe.blk"
        probe_js = "/sdcard/FIRST/blocks/ZZTest_Probe.js"
        self.hub_push(probe, PROBE_BLK)
        self.hub_push(probe_js, PROBE_JS)
        status, payload = self.call(srv, token, "POST", "/sync",
                                    {"note": "ZZTest probe added", "status": "untested draft", "push": False, "autoWifi": False})
        self.result("sync with probe", status == 200 and payload.get("committed"), json.dumps(payload))
        robot = payload.get("robot")
        tracked = self.robot_git(robot, "ls-files", "blocks", "java").splitlines()
        self.result("probe .blk and .js in commit",
                    "blocks/ZZTest_Probe.blk" in tracked and "blocks/ZZTest_Probe.js" in tracked)
        extras = [t for t in tracked if not lh.keep_in_repo(t)]
        self.result("commit holds only programs and java/src", not extras, ", ".join(extras[:10]))
        self.shell("rm", "-f", probe)
        self.shell("rm", "-f", probe_js)
        status, payload = self.call(srv, token, "POST", "/sync",
                                    {"note": "ZZTest probe removed", "status": "untested draft", "push": False, "autoWifi": False})
        self.result("sync after delete", status == 200 and payload.get("committed"), json.dumps(payload))
        tracked = self.robot_git(robot, "ls-files", "blocks").splitlines()
        self.result("probe deleted in commit",
                    "blocks/ZZTest_Probe.blk" not in tracked and "blocks/ZZTest_Probe.js" not in tracked)

    def restore_round_trip(self, srv, token) -> None:
        self.step("5. Restore round trip")
        stamp = f"// smoke run {lh.make_timestamp()}\n"  # new content each run, so the sync commits
        self.hub_push(f"{TEAMCODE}/ZZTest_ProbeOp.java", PROBE_OPMODE + stamp)
        self.hub_push(f"{TEAMCODE}/ZZTest_ProbeHelper.java", PROBE_HELPER)
        self.hub_push("/sdcard/FIRST/blocks/ZZTest_ProbeBlocks.blk", PROBE_BLK)
        self.hub_push("/sdcard/FIRST/blocks/ZZTest_ProbeBlocks.js", PROBE_JS)
        status, payload = self.call(srv, token, "POST", "/sync",
                                    {"note": "ZZTest probe opmode", "status": "untested draft", "push": False,
                                     "autoWifi": False, "blocksPrograms": ["ZZTest_ProbeBlocks"]})
        if not self.result("sync of one Blocks program + all Java", status == 200 and payload.get("commitHash"),
                           json.dumps(payload)):
            return
        commit = payload["commitHash"]
        changed = self.robot_git(payload.get("robot"), "show", "--name-only", "--relative", "--format=",
                                 "HEAD").splitlines()
        self.result("commit touched only that program in blocks/",
                    {c for c in changed if c.startswith("blocks/")}
                    <= {"blocks/ZZTest_ProbeBlocks.blk", "blocks/ZZTest_ProbeBlocks.js"}, ", ".join(changed[:10]))
        status, hs = self.call(srv, token, "POST", "/hub-status", {"blocksProgram": "ZZTest_ProbeBlocks"})
        self.result("hub-status: program same as backup", status == 200 and (hs.get("blocks") or {}).get("matchesBackup"),
                    json.dumps(hs))
        self.result("hub-status: all Java same as backup", status == 200 and (hs.get("java") or {}).get("matchesBackup"),
                    json.dumps(hs))
        java_dir = "java/src/org/firstinspires/ftc/teamcode"
        files = [f"{java_dir}/ZZTest_ProbeOp.java", f"{java_dir}/ZZTest_ProbeHelper.java",
                 "blocks/ZZTest_ProbeBlocks.blk"]
        prefix = f"ZZTest_R{commit}"
        body = {"commitHash": commit, "newName": prefix, "files": files, "autoWifi": False}
        status, payload = self.call(srv, token, "POST", "/restore", body)
        self.result("restore", status == 200, json.dumps(payload))
        restored_names = payload.get("restoredFiles", [])
        for f in restored_names:
            folder = "/sdcard/FIRST/blocks" if f.endswith((".blk", ".js")) else TEAMCODE
            self.created_on_hub.add(f"{folder}/{f}")
        self.result("Blocks .js restored with its .blk",
                    f"{prefix}_ZZTest_ProbeBlocks.js" in restored_names
                    and self.hub_exists(f"/sdcard/FIRST/blocks/{prefix}_ZZTest_ProbeBlocks.js"))
        restored = f"{TEAMCODE}/{prefix}_ZZTest_ProbeOp.java"
        rc, text, _ = self.shell("cat", restored)
        self.result("renamed class on Hub", rc == 0 and f"class {prefix}_ZZTest_ProbeOp" in text
                    and f"{prefix}_ZZTest_ProbeHelper" in text)
        status, payload = self.call(srv, token, "POST", "/restore", body)
        self.result("second restore gives 409 name_collision",
                    status == 409 and payload.get("code") == "name_collision", json.dumps(payload))
        keep = dict(body, newName="", files=["blocks/ZZTest_ProbeBlocks.blk"])
        status, payload = self.call(srv, token, "POST", "/restore", keep)
        self.result("restore with original names refuses to replace",
                    status == 409 and payload.get("code") == "name_collision", json.dumps(payload))
        print(f"  Restored OpMode for the manual Build check: '{prefix} ZZTest Probe'")

    def wifi_switch(self) -> None:
        self.step("6. Wi-Fi switch")
        if not (self.args.hub_ssid and self.args.internet_ssid):
            self.result("Wi-Fi switch", False, "--wifi needs --hub-ssid and --internet-ssid")
            return
        if not self.args.yes:
            input(f"  Connect the laptop to '{self.args.internet_ssid}' now, then press Enter...")
        srv, token = self.start_helper(auto_wifi=True)
        try:
            status, payload = self.call(srv, token, "POST", "/sync", {
                "note": "ZZTest Wi-Fi switch", "status": "untested draft", "push": True, "autoWifi": True})
            self.result("sync with auto Wi-Fi switch", status == 200, json.dumps(payload))
            self.result("push over internet Wi-Fi", bool(payload.get("pushed")), payload.get("pushError") or "")
        finally:
            srv.shutdown()

    def cleanup(self) -> None:
        self.step("7. Clean up ZZTest_ files on the Hub")
        leftovers = []
        for d in ("/sdcard/FIRST/blocks", TEAMCODE):
            rc, out, _ = self.shell("ls", "-1", d)
            for name in out.splitlines():
                name = name.strip()
                if name.startswith(PREFIX) or name == "zztest_pkg":
                    path = f"{d}/{name}"
                    if name == "zztest_pkg":
                        self.shell("rmdir", path)
                    else:
                        self.shell("rm", "-f", path)
        for d in ("/sdcard/FIRST/blocks", TEAMCODE):
            rc, out, _ = self.shell("ls", "-1", d)
            leftovers += [f"{d}/{n.strip()}" for n in out.splitlines()
                          if n.strip().startswith(PREFIX) or n.strip() == "zztest_pkg"]
        self.result("no ZZTest_ files remain", not leftovers, ", ".join(leftovers))
        print("  Press Refresh Projects in the Hub's web page so it forgets the removed files.")


MANUAL = """
=== Manual checks (only a person can see these) ===
  [ ] Run with --keep-restored, then press Build in OnBot Java: it builds with no errors.
      Afterwards run with --cleanup-only to remove the ZZTest_ files.
  [ ] The restored OpMode shows in the Driver Station list under its new name.
  [ ] Blocks editor: after Refresh Projects, a restored Blocks program opens and looks the same.
  [ ] The real popup in Firefox and Chrome: one sync and one restore each.
  [ ] Clean-up ran: no ZZTest_ files remain on the Hub.
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--robot-repo", type=Path, required=True, help="a THROWAWAY robot repo clone")
    ap.add_argument("--adb", default="adb")
    ap.add_argument("--hub-host", default="192.168.43.1")
    ap.add_argument("--record-only", action="store_true", help="steps 0-3 only")
    ap.add_argument("--keep-restored", action="store_true",
                    help="skip clean-up so you can Build and check the Driver Station, then run again")
    ap.add_argument("--wifi", action="store_true", help="also run the Wi-Fi switch step")
    ap.add_argument("--hub-ssid")
    ap.add_argument("--internet-ssid")
    ap.add_argument("--cleanup-only", action="store_true", help="only delete ZZTest_ files on the Hub")
    ap.add_argument("--yes", action="store_true", help="skip the confirmations")
    # Hooks so the script itself can be tested against the fake Hub.
    ap.add_argument("--hub-http-port", type=int, default=8080, help=argparse.SUPPRESS)
    ap.add_argument("--wifi-tool-dir", help=argparse.SUPPRESS)
    ap.add_argument("--recordings-dir", type=Path, default=DEFAULT_RECORDINGS, help=argparse.SUPPRESS)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT, help=argparse.SUPPRESS)
    args = ap.parse_args()
    args.robot_repo = args.robot_repo.expanduser().resolve()

    if not args.record_only and not args.cleanup_only and not args.yes:
        print(f"This will commit ZZTest files to {args.robot_repo}.")
        if input("Type 'throwaway' to confirm it is a throwaway repo: ").strip() != "throwaway":
            print("Stopped.")
            return 1

    s = Session(args)
    if args.cleanup_only:
        if not s.preflight():
            return 1
        s.cleanup()
        return 0 if all(ok for _, ok, _ in s.results) else 1
    if not s.preflight() or not s.safety_backup():
        print("\nStopped before touching the Hub.")
        return 1
    try:
        s.record()
        s.layout()
        if not args.record_only:
            srv, token = s.start_helper()
            try:
                s.sync_round_trip(srv, token)
                s.restore_round_trip(srv, token)
            finally:
                srv.shutdown()
            if args.wifi:
                s.wifi_switch()
    finally:
        if args.keep_restored:
            print("\nSkipping clean-up (--keep-restored). Run again without it to remove ZZTest_ files.")
        else:
            s.cleanup()

    failed = [r for r in s.results if not r[1]]
    print(f"\n{len(s.results) - len(failed)} passed, {len(failed)} failed")
    summary = s.out / f"smoke-{lh.make_timestamp()}.json"
    summary.parent.mkdir(exist_ok=True)
    summary.write_text(json.dumps([{"check": n, "ok": ok, "detail": d} for n, ok, d in s.results], indent=2))
    print(f"Summary saved to {summary}")
    print(MANUAL)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
