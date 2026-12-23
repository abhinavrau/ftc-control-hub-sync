#!/usr/bin/env python3
"""Salsanator (FTC Control Hub Sync & Backup): local helper daemon (spec v1.1).

Runs on a student laptop, listens on 127.0.0.1 only, and is driven by the
browser extension popup. It pulls Blocks and OnBot Java files off the Control
Hub with adb, commits them to the team's robot repo, and restores picked files
from an old commit back onto the Hub under a new name.

Python 3.10+ standard library only. Start it with:

    python3 scripts/local_helper.py            (reads config.local.json)
    python3 scripts/local_helper.py --config path/to/config.json
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blocks_pictures as pictures  # noqa: E402
import robots as robotreg  # noqa: E402

VERSION = "1.3.0"

TOOL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = TOOL_ROOT / "config.local.json"

STATUSES = ("tested on bot", "compiles only", "untested draft")
HUB_FIRST = "/sdcard/FIRST"
HUB_BLOCKS = "/sdcard/FIRST/blocks"
HUB_JAVA = "/sdcard/FIRST/java"
HUB_JAVA_SRC = HUB_JAVA + "/src"
# A real Hub's blocks/ holds X.blk (the program) and X.js (what the Hub runs,
# generated from X.blk), plus Hub bookkeeping such as clipboard.xml and a
# projectslock/ folder. java/ holds src/ beside build output, libraries and the
# Hub's own srcBackups/, so only java/src is pulled.
BLOCKS_KEEP_SUFFIXES = (".blk", ".js")
SRC_SKIP_SUFFIXES = (".tmp",)  # e.g. <uuid>.mtpmgr.tmp left by the Hub's file manager
# The Blocks editor's own rule for program names (isValidProjectName).
BLOCKS_NAME_RE = re.compile(r"^[A-Za-z0-9 !#$%&'()+,\-.;=@\[\]^_{}~]{1,100}$")
BLOCKS_PROGRAMS_MAX = 20

HASH_RE = re.compile(r"^[0-9a-f]{4,40}$")
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,29}$")
TS_FORMAT = "%Y-%m-%dT%H-%M-%S"
TS_DIR_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2})(?:-(\d+))?$")
NOTE_MAX = 200
MAX_BODY = 64 * 1024
TOKEN_MIN = 24
TOKEN_PLACEHOLDER = "REPLACE_ME"
EXTENSION_SCHEMES = ("chrome-extension", "moz-extension")

DEFAULTS: dict[str, Any] = {
    "helper_token": None,
    "code_repo_path": None,
    "auto_wifi": False,
    "hub_ssid": "",
    "internet_ssid": "",
    "macos_wifi_device": "en0",
    # Wi-Fi name -> password. macOS 15 joins a saved network from the command line only
    # when given its password; Windows and Linux use their saved profiles.
    "wifi_passwords": {},
    "auto_push": False,
    "backup_keep": 20,
    "allowed_origins": [],
    # Hooks for testing and unusual setups. Students never set these.
    "helper_port": 47821,
    "hub_host": "192.168.43.1",
    "hub_http_port": 8080,
    "hub_adb_port": 5555,
    "adb_path": "adb",
    "git_path": "git",
    "wifi_tool_dir": "",
    "backups_dir": "",
    "wifi_settle_s": 1.5,
    "hub_poll_tries": 8,
    "hub_poll_interval_s": 1.0,
    "push_wait_s": 5.0,
    "command_timeout_s": 120.0,
    # Pages and pictures of Blocks programs (blocks-docs/ and robot-config/README.md in the robot repo).
    "blocks_pictures": True,
    "robot_config": True,        # back up the Hub's robot configurations into robot-config/
    "picture_browser": "",       # a browser to draw with; empty finds Chrome, Edge, Brave or Firefox
    "picture_timeout_s": 180.0,
    "picture_format": "svg",     # svg (small in git, even after edits), webp or png
    "cache_dir": "",             # copies of the Hub's Blocks editor files; default cache/ in the tool folder
}


# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------

class ConfigError(Exception):
    """The config is unusable; the helper refuses to start."""


class HelperError(Exception):
    """An error that becomes a non-2xx JSON response."""

    def __init__(self, status: int, code: str, message: str, **extra: Any):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.extra = extra

    def body(self) -> dict:
        return error_body(self.message, self.code, **self.extra)


def error_body(message: str, code: str, **extra: Any) -> dict:
    body = {"success": False, "error": message, "code": code}
    body.update(extra)
    return body


# --------------------------------------------------------------------------
# Small pure helpers (unit tested)
# --------------------------------------------------------------------------

def validate_note(note: Any) -> str:
    if not isinstance(note, str) or not note.strip():
        raise HelperError(400, "bad_request", "Note is required.")
    note = note.strip()
    if "\n" in note or "\r" in note:
        raise HelperError(400, "bad_request", "Note must be one line.")
    if len(note) > NOTE_MAX:
        raise HelperError(400, "bad_request", f"Note must be at most {NOTE_MAX} characters.")
    return note


def validate_status(status: Any) -> str:
    if status not in STATUSES:
        raise HelperError(
            400, "bad_request",
            "Status must be one of: " + ", ".join(STATUSES) + ".")
    return status


def validate_hash(value: Any) -> str:
    if not isinstance(value, str) or not HASH_RE.match(value):
        raise HelperError(404, "unknown_commit",
                          "Commit hash must be 4 to 40 lowercase hex characters.")
    return value


def validate_prefix(value: Any) -> str:
    """Validate newName and return the prefix used to join names.

    An empty newName keeps the original names (for setting up a new or wiped
    Hub); the name-collision check still refuses to overwrite anything.
    """
    if value == "":
        return ""
    if not isinstance(value, str) or not NAME_RE.match(value):
        raise HelperError(
            400, "bad_request",
            "New name must start with a letter and use only letters, digits and "
            "underscores (at most 30 characters).")
    return value.rstrip("_")


def joined_name(prefix: str, filename: str) -> str:
    return f"{prefix}_{filename}" if prefix else filename


def validate_blocks_programs(value: Any) -> list[str] | None:
    """Validate sync's blocksPrograms: None (absent) means every Blocks program."""
    if value is None:
        return None
    if (not isinstance(value, list) or len(value) > BLOCKS_PROGRAMS_MAX
            or not all(isinstance(v, str) and BLOCKS_NAME_RE.match(v) and v.strip(" .") for v in value)):
        raise HelperError(400, "bad_request",
                          "blocksPrograms must be a list of Blocks program names.")
    return list(dict.fromkeys(value))


def git_blob_ids(data: bytes) -> set[str]:
    """Git blob ids the file could have once committed (as is, or with CRLF made LF)."""
    ids = set()
    for d in {data, data.replace(b"\r\n", b"\n")}:
        ids.add(hashlib.sha1(b"blob %d\0" % len(d) + d).hexdigest())
    return ids


def make_timestamp(now: datetime | None = None) -> str:
    return (now or datetime.now()).strftime(TS_FORMAT)


def unique_backup_dir(backups: Path, ts: str) -> Path:
    """backups/<ts>, or <ts>-N with N above any suffix already used for <ts>.

    Picking above the highest suffix (not the first free one) matters because
    pruning deletes the oldest folders: reusing a freed lower name would make
    the newest backup sort as the oldest.
    """
    used = []
    if backups.is_dir():
        for p in backups.iterdir():
            m = TS_DIR_RE.match(p.name)
            if m and m.group(1) == ts:
                used.append(int(m.group(2) or 1))
    if not used:
        return backups / ts
    return backups / f"{ts}-{max(used) + 1}"


def backup_sort_key(name: str) -> tuple[str, int]:
    m = TS_DIR_RE.match(name)
    if not m:
        return ("", 0)
    return (m.group(1), int(m.group(2) or 1))


def backups_to_prune(names: list[str], keep: int) -> list[str]:
    """Return backup folder names to delete, oldest first, keeping `keep` newest."""
    ours = sorted((n for n in names if TS_DIR_RE.match(n)), key=backup_sort_key)
    if keep <= 0:
        return ours
    return ours[:-keep] if len(ours) > keep else []


_JAVA_TOKEN_RE = re.compile(
    r'(?P<textblock>"""[\s\S]*?""")'
    r'|(?P<string>"(?:[^"\\\n]|\\.)*")'
    r"|(?P<char>'(?:[^'\\\n]|\\.)*')"
    r"|(?P<comment>//[^\n]*|/\*[\s\S]*?\*/)"
    r"|(?P<opmode>@(?:Autonomous|TeleOp)\s*\()"
)
_NAME_ASSIGN_RE = re.compile(r"\bname\s*=\s*$")


def _annotation_end(text: str, start: int) -> int:
    """Index just past the ')' closing the annotation whose '(' ends at start."""
    depth, i = 1, start
    while i < len(text):
        m = _JAVA_TOKEN_RE.match(text, i)
        if m and m.lastgroup in ("textblock", "string", "char", "comment"):
            i = m.end()
            continue
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return len(text)


def _rename_java_text(text: str, class_re: re.Pattern, prefix: str, in_opmode: bool = False) -> str:
    rename = lambda code: class_re.sub(lambda m: f"{prefix}_{m.group(1)}", code)  # noqa: E731
    out: list[str] = []
    pos = 0
    for m in _JAVA_TOKEN_RE.finditer(text):
        if m.start() < pos:
            continue
        out.append(rename(text[pos:m.start()]))
        kind = m.lastgroup
        if kind == "opmode":
            end = _annotation_end(text, m.end())
            out.append(m.group(0))
            out.append(_rename_java_text(text[m.end():end], class_re, prefix, in_opmode=True))
            pos = end
            continue
        if kind == "comment":
            out.append(rename(m.group(0)))
        elif kind == "string" and in_opmode and _NAME_ASSIGN_RE.search(text[:m.start()]):
            out.append(f'"{prefix} {m.group(0)[1:]}')
        else:  # string and char literals are data: hardware names, telemetry labels
            out.append(m.group(0))
        pos = m.end()
    out.append(rename(text[pos:]))
    return "".join(out)


def rename_java_sources(sources: dict[str, str], prefix: str) -> dict[str, str]:
    """Rename every restored class X to <prefix>_X across the restored files.

    `sources` maps original file paths (e.g. "java/src/.../AutoBlue.java") to
    their text. Returns new text keyed by the same paths. Class names are the file
    stems, replaced on Java identifier boundaries in code and comments. String
    and char literals are left alone, because they hold hardware-map names and
    telemetry labels, except the name in @Autonomous(name="...") and
    @TeleOp(name="..."), which gets "<prefix> " in front so the Driver Station
    does not list two OpModes with the same name.
    """
    classes = sorted({Path(n).stem for n in sources if n.endswith(".java")},
                     key=len, reverse=True)
    if not classes:
        return dict(sources)
    class_re = re.compile(
        r"(?<![\w$])(" + "|".join(re.escape(c) for c in classes) + r")(?![\w$])")
    return {fname: _rename_java_text(text, class_re, prefix) for fname, text in sources.items()}


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------

def load_config_file(path: Path) -> dict:
    if not path.exists():
        raise ConfigError(
            f"Config file not found: {path}. Copy config.local.example.json to "
            "config.local.json and fill it in.")
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise ConfigError(f"Could not read {path}: {e}") from e
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must hold a JSON object.")
    return data


def _git_toplevel(git: str, path: Path) -> Path | None:
    rc, out, _ = run_cmd([git, "rev-parse", "--show-toplevel"], cwd=path, timeout=30)
    if rc != 0 or not out:
        return None
    return Path(out).resolve()


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def build_config(raw: dict, tool_root: Path = TOOL_ROOT) -> dict:
    """Merge defaults, validate, and resolve paths. Raises ConfigError."""
    cfg = dict(DEFAULTS)
    cfg.update(raw)

    token = cfg.get("helper_token")
    if not isinstance(token, str) or not token:
        raise ConfigError(
            "helper_token is missing. Generate one with:\n"
            '  python3 -c "import secrets; print(secrets.token_hex(16))"\n'
            "and paste it into config.local.json and the extension settings.")
    if token.startswith(TOKEN_PLACEHOLDER):
        raise ConfigError("helper_token is still the placeholder. Replace it with a random token.")
    if len(token) < TOKEN_MIN:
        raise ConfigError(f"helper_token must be at least {TOKEN_MIN} characters.")

    for key in ("auto_wifi", "auto_push", "blocks_pictures", "robot_config"):
        if not isinstance(cfg[key], bool):
            raise ConfigError(f"{key} must be true or false.")
    for key in ("hub_ssid", "internet_ssid", "macos_wifi_device", "hub_host",
                "adb_path", "git_path", "wifi_tool_dir", "backups_dir", "picture_browser", "cache_dir"):
        if not isinstance(cfg[key], str):
            raise ConfigError(f"{key} must be a string.")
    for key in ("backup_keep", "helper_port", "hub_http_port", "hub_adb_port", "hub_poll_tries"):
        if not isinstance(cfg[key], int) or isinstance(cfg[key], bool) or cfg[key] < 0:
            raise ConfigError(f"{key} must be a whole number.")
    if cfg["backup_keep"] < 1:
        raise ConfigError("backup_keep must be at least 1.")
    for key in ("wifi_settle_s", "hub_poll_interval_s", "push_wait_s", "command_timeout_s",
                "picture_timeout_s"):
        if not isinstance(cfg[key], (int, float)) or isinstance(cfg[key], bool) or cfg[key] < 0:
            raise ConfigError(f"{key} must be a number of seconds.")
    if cfg["picture_format"] not in pictures.PICTURE_FORMATS:
        raise ConfigError("picture_format must be " + ", ".join(pictures.PICTURE_FORMATS) + ".")
    pw = cfg["wifi_passwords"]
    if not isinstance(pw, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in pw.items()):
        raise ConfigError("wifi_passwords must map Wi-Fi names to passwords.")
    origins = cfg["allowed_origins"]
    if not isinstance(origins, list) or not all(isinstance(o, str) for o in origins):
        raise ConfigError("allowed_origins must be a list of strings.")
    cfg["allowed_origins"] = [o.rstrip("/") for o in origins]

    git = cfg["git_path"]
    if shutil.which(git) is None:
        raise ConfigError(f"Git was not found ({git}). Install Git and try again.")

    repo_raw = cfg.get("code_repo_path")
    if not isinstance(repo_raw, str) or not repo_raw.strip():
        raise ConfigError("code_repo_path is missing. Set it to your robot code repo folder.")
    repo = Path(repo_raw).expanduser()
    if not repo.is_dir():
        raise ConfigError(f"code_repo_path does not exist: {repo}")
    top = _git_toplevel(git, repo)
    if top is None:
        raise ConfigError(f"code_repo_path is not a Git repository: {repo}")
    tool_top = _git_toplevel(git, tool_root) if tool_root.is_dir() else None
    if top == tool_root.resolve() or (tool_top is not None and top == tool_top):
        raise ConfigError(
            "code_repo_path points at this sync tool's own repo. Use the team's "
            "separate robot code repo.")
    cfg["code_repo_path"] = top

    backups = Path(cfg["backups_dir"]).expanduser() if cfg["backups_dir"] else Path("backups")
    if not backups.is_absolute():
        backups = tool_root / backups
    if _is_within(backups, top):
        raise ConfigError(
            f"backups_dir ({backups}) is inside the robot repo. It must live outside it "
            "so backups are never committed.")
    cfg["backups_dir"] = backups

    cache = Path(cfg["cache_dir"]).expanduser() if cfg["cache_dir"] else Path("cache")
    if not cache.is_absolute():
        cache = tool_root / cache
    if _is_within(cache, top):
        raise ConfigError(f"cache_dir ({cache}) is inside the robot repo. It must live outside it.")
    cfg["cache_dir"] = cache
    return cfg


# --------------------------------------------------------------------------
# Processes
# --------------------------------------------------------------------------

def run_cmd(cmd: list[str], cwd: Path | None = None, timeout: float = 120.0,
            binary: bool = False, env: dict | None = None) -> tuple[int, Any, str]:
    """Run one external program. Never raises for ordinary failures.

    Returns (returncode, stdout, stderr). stdout is bytes when binary is set.
    127 means the program was not found and 124 means it timed out.
    """
    full_env = None
    if env:
        full_env = dict(os.environ)
        full_env.update(env)
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            env=full_env,
        )
    except FileNotFoundError:
        return 127, (b"" if binary else ""), f"Program not found: {cmd[0]}"
    except PermissionError as e:
        return 126, (b"" if binary else ""), f"Cannot run {cmd[0]}: {e}"
    except subprocess.TimeoutExpired:
        return 124, (b"" if binary else ""), f"{Path(cmd[0]).name} timed out after {timeout:g} s"
    err = proc.stderr.decode("utf-8", "replace").strip()
    if binary:
        return proc.returncode, proc.stdout, err
    return proc.returncode, proc.stdout.decode("utf-8", "replace").strip(), err


def _combined(out: str, err: str) -> str:
    return "\n".join(s for s in (out, err) if s).strip()


def _rmtree(path: Path) -> None:
    def onerror(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    if not path.exists():
        return
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=onerror)
    else:
        shutil.rmtree(path, onerror=onerror)


def count_files(path: Path) -> int:
    return sum(1 for p in path.rglob("*") if p.is_file())


def keep_in_repo(rel: str) -> bool:
    """Whether a pulled file (repo-relative, like blocks/X.blk) belongs in the commit."""
    parts = rel.split("/")
    if parts[0] == "blocks":
        return len(parts) == 2 and parts[1].endswith(BLOCKS_KEEP_SUFFIXES)
    if parts[:2] == ["java", "src"]:
        return len(parts) > 2 and not parts[-1].endswith(SRC_SKIP_SUFFIXES)
    return False


def adb_connect(adb_path: str, target: str, timeout: float, log=None) -> tuple[str, str]:
    """Connect adb to the Hub and check the link really works.

    adb can answer "already connected" for a link that died when the Wi-Fi
    dropped or the Hub restarted; every later command then fails with "device
    offline". So after connecting, ask for the device state, and if it is not
    "device", disconnect and connect again; if that doesn't help, restart this
    laptop's adb server (it can hold on to the dead link) and connect a last
    time. Still offline after that means the Hub's side is stuck, which only
    turning the Hub off and on fixes (seen after the laptop's Wi-Fi switched).

    Returns (outcome, detail). outcome is "ok", "no_adb", "refused" or "offline".
    """
    def run(*args: str) -> tuple[int, str]:
        rc, out, err = run_cmd([adb_path, *args], timeout=timeout)
        return rc, _combined(out, err)

    def ready() -> tuple[bool, str]:
        rc, text = run("-s", target, "get-state")
        return rc == 0 and text.strip() == "device", text

    detail = ""
    for attempt in range(3):
        rc, text = run("connect", target)
        if rc in (124, 126, 127):
            return "no_adb", text
        if "connected to" not in text:
            return "refused", text or f"exit {rc}"
        ok, detail = ready()
        if ok:
            if attempt and log:
                log("adb reconnected to the Hub")
            return "ok", text
        if attempt == 0:
            if log:
                log(f"adb lists the Hub but it is not ready ({detail or 'no state'}); reconnecting")
            run("disconnect", target)
        elif attempt == 1:
            if log:
                log("Still not ready; restarting adb on this laptop")
            run("kill-server")
            run("start-server")
    return "offline", detail


# --------------------------------------------------------------------------
# The helper
# --------------------------------------------------------------------------

class Helper:
    def __init__(self, cfg: dict, log=None):
        self.cfg = cfg
        self.repo: Path = cfg["code_repo_path"]
        self.backups: Path = cfg["backups_dir"]
        self.lock = threading.Lock()
        self._busy_kind: str | None = None
        self._last_op: dict | None = None
        self._state_lock = threading.Lock()
        # What a running operation will do and where it is, for the popup's live status.
        self._plan: list[str] = []
        self._step: str | None = None
        self._log = log or (lambda msg: print(msg, file=sys.stderr, flush=True))
        self.editor = pictures.EditorFiles(cfg["cache_dir"] / "blocks-editor", log=self.log)
        self.drawer = pictures.Drawer(self.editor, log=self.log)

    # ---- plumbing -------------------------------------------------------

    def log(self, msg: str) -> None:
        self._log(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")

    @property
    def adb_target(self) -> str:
        return f"{self.cfg['hub_host']}:{self.cfg['hub_adb_port']}"

    def adb(self, *args: str, device: bool = True) -> tuple[int, str, str]:
        cmd = [self.cfg["adb_path"]]
        if device:
            cmd += ["-s", self.adb_target]
        cmd += list(args)
        return run_cmd(cmd, timeout=self.cfg["command_timeout_s"])

    def git(self, *args: str, binary: bool = False, env: dict | None = None):
        return run_cmd([self.cfg["git_path"], *args], cwd=self.repo,
                       timeout=self.cfg["command_timeout_s"], binary=binary, env=env)

    def git_ok(self, *args: str, what: str) -> str:
        rc, out, err = self.git(*args)
        if rc != 0:
            raise HelperError(500, "git_failed", f"{what} failed: {_combined(out, err) or f'exit {rc}'}")
        return out

    @contextlib.contextmanager
    def operation(self, kind: str, record_result: bool = True):
        # A hub-status check is short and only reads; a sync or restore waits for it.
        got = self.lock.acquire(blocking=False)
        if not got and kind != "hub-status" and self._busy_kind == "hub-status":
            got = self.lock.acquire(timeout=self.cfg["command_timeout_s"])
        if not got:
            raise HelperError(409, "busy",
                              f"The helper is busy with a {self._busy_kind or 'task'}. Try again when it finishes.")
        self._busy_kind = kind
        record: dict = {}
        try:
            yield record
        except HelperError as e:
            if record_result:
                self._record(kind, e.body())
            raise
        except Exception as e:  # unexpected: still report it
            if record_result:
                self._record(kind, error_body(f"Unexpected error: {e}", "internal_error"))
            raise
        else:
            if record_result:
                self._record(kind, record)
        finally:
            with self._state_lock:
                self._plan, self._step = [], None
            self._busy_kind = None
            self.lock.release()

    # Step names the popup shows while an operation runs (see STEP_TEXT in popup.js).
    def plan(self, steps: list[str]) -> None:
        with self._state_lock:
            self._plan, self._step = list(steps), None

    def step(self, name: str) -> None:
        """Mark a step as running. A step that wasn't planned goes right after the current one."""
        with self._state_lock:
            if name not in self._plan:
                at = self._plan.index(self._step) + 1 if self._step in self._plan else 0
                self._plan.insert(at, name)
            self._step = name

    def progress(self) -> dict | None:
        with self._state_lock:
            if not self._plan or self._busy_kind in (None, "hub-status"):
                return None
            return {"kind": self._busy_kind, "steps": list(self._plan), "step": self._step}

    def _record(self, kind: str, result: dict) -> None:
        with self._state_lock:
            self._last_op = {"kind": kind, "finishedAt": make_timestamp(), "result": result}

    # ---- network --------------------------------------------------------

    def hub_reachable(self, timeout: float = 0.8) -> bool:
        try:
            with socket.create_connection((self.cfg["hub_host"], self.cfg["hub_http_port"]), timeout=timeout):
                return True
        except OSError:
            return False

    def wifi_command(self, ssid: str) -> list[str] | None:
        plat = sys.platform
        if plat == "win32":
            name, args = "netsh", ["wlan", "connect", f"name={ssid}"]
        elif plat == "darwin":
            name, args = "networksetup", ["-setairportnetwork", self.cfg["macos_wifi_device"], ssid]
            password = self.cfg["wifi_passwords"].get(ssid)
            if password:
                args.append(password)
        elif plat.startswith("linux"):
            name, args = "nmcli", ["device", "wifi", "connect", ssid]
        else:
            return None
        return [_wifi_tool(name, self.cfg["wifi_tool_dir"]), *args]

    def switch_wifi(self, ssid: str) -> tuple[bool, str]:
        cmd = self.wifi_command(ssid)
        if cmd is None:
            return False, f"Wi-Fi switching is not supported on {sys.platform}."
        self.log(f"Switching Wi-Fi to '{ssid}'")
        rc, out, err = run_cmd(cmd, timeout=self.cfg["command_timeout_s"])
        said = _combined(out, err)
        # macOS networksetup exits 0 even when it could not join.
        if rc != 0 or WIFI_FAILED_RE.search(said):
            detail = said or f"exit {rc}"
            self.log(f"Wi-Fi switch to '{ssid}' failed: {detail}")
            if sys.platform == "darwin" and not self.cfg["wifi_passwords"].get(ssid):
                detail += (f" A Mac needs the password for '{ssid}' to switch to it: add it on the "
                           "setup page (More options, then Change robot code folder or redo setup).")
            return False, detail
        return True, ""

    def ensure_hub(self, auto_wifi: bool, hub_ssid: str) -> None:
        if self.hub_reachable(0.8) or not auto_wifi:
            return
        if not hub_ssid:
            raise HelperError(502, "hub_unreachable",
                              "The Hub is not reachable and no Hub Wi-Fi name is set, so the helper "
                              "cannot switch to it.")
        self.step("joining_robot_wifi")
        ok, detail = self.switch_wifi(hub_ssid)
        if not ok:
            raise HelperError(502, "hub_unreachable", f"Could not switch Wi-Fi to '{hub_ssid}': {detail}")
        time.sleep(self.cfg["wifi_settle_s"])
        for _ in range(self.cfg["hub_poll_tries"]):
            if self.hub_reachable(1.0):
                return
            time.sleep(self.cfg["hub_poll_interval_s"])
        raise HelperError(502, "hub_unreachable",
                          f"Switched Wi-Fi to '{hub_ssid}' but the Hub at "
                          f"{self.cfg['hub_host']}:{self.cfg['hub_http_port']} did not answer.")

    def connect_adb(self) -> None:
        outcome, text = adb_connect(self.cfg["adb_path"], self.adb_target,
                                    self.cfg["command_timeout_s"], log=self.log)
        if outcome == "no_adb":
            raise HelperError(502, "adb_failed",
                              f"{text}. Install Android Platform Tools or set adb_path in the config.")
        if outcome == "ok":
            return
        if outcome == "offline":
            self.log(f"The Hub's adb link is stuck: {text or 'offline'}")
            raise HelperError(
                502, "hub_stuck",
                "The Control Hub's connection is stuck. This can happen after the laptop's Wi-Fi "
                "switches away and back. Turn the Hub off and on, wait until its light is green, "
                "then try again (rejoin the Hub's Wi-Fi first if the laptop left it). "
                "Your code on the Hub is safe.")
        if not self.hub_reachable(0.8):
            raise HelperError(502, "hub_unreachable",
                              f"Cannot reach the Control Hub at {self.cfg['hub_host']}. "
                              "Join the Hub's Wi-Fi network and try again.")
        raise HelperError(502, "adb_failed", f"adb connect {self.adb_target} failed: {text}")

    # ---- robots ---------------------------------------------------------

    def _registry(self, commit: str | None = None) -> robotreg.Robots:
        """robots.json now, or as it was at a commit (no robots when it isn't there)."""
        if commit is None:
            path = self.repo / robotreg.ROBOTS_FILE
            try:
                text = path.read_text(encoding="utf-8") if path.is_file() else None
            except OSError as e:
                raise HelperError(500, "git_failed", f"Could not read {path}: {e}") from e
        else:
            rc, text, _ = self.git("show", f"{commit}:{robotreg.ROBOTS_FILE}")
            if rc != 0:
                text = None
        try:
            return robotreg.Robots.loads(text)
        except robotreg.RobotsError as e:
            raise HelperError(500, "bad_robots_file", str(e)) from e

    def _write_registry(self, reg: robotreg.Robots) -> None:
        """Write robots.json and robots/README.md (the list GitHub shows)."""
        try:
            (self.repo / robotreg.ROBOTS_FILE).write_text(reg.dumps(), encoding="utf-8")
            folder = self.repo / robotreg.ROBOTS_DIR
            folder.mkdir(exist_ok=True)
            pages = {r.name: (self.repo / r.folder / pictures.DOCS_DIR / pictures.INDEX_FILE).is_file()
                     for r in reg.robots}
            (folder / robotreg.INDEX_FILE).write_text(robotreg.index(reg, pages), encoding="utf-8")
        except OSError as e:
            raise HelperError(500, "git_failed", f"Could not update {robotreg.ROBOTS_FILE}: {e}") from e

    def _hub_serial(self) -> str:
        """The connected Hub's serial number. It never changes, unlike the Hub's name."""
        rc, out, err = self.adb("shell", "getprop", "ro.serialno")
        serial = out.strip()
        if rc != 0 or not robotreg.SERIAL_RE.fullmatch(serial):
            raise HelperError(502, "adb_failed", "Could not read the Control Hub's serial number: "
                              f"{_combined(out, err) or f'exit {rc}'}")
        return serial

    def _hub_name(self) -> str | None:
        """The Hub's name (its Wi-Fi name too). The file also holds the Wi-Fi password: only the name is kept."""
        url = f"http://{self.cfg['hub_host']}:{self.cfg['hub_http_port']}/js/rcInfo.json"
        try:
            with urlopen(url, timeout=5) as r:
                info = json.loads(r.read(1_000_000).decode("utf-8", "replace"))
        except Exception as e:  # http.client errors aren't OSErrors
            self.log(f"Robots: could not read the Hub's name: {type(e).__name__}")
            return None
        name = info.get("deviceName") if isinstance(info, dict) else None
        return name if isinstance(name, str) else None

    def _quick_robot(self) -> dict | None:
        """Which robot the Hub on the Wi-Fi now is, for /status: the popup polls it, so it
        notices when the laptop joins another robot's Hub. One small web request, no adb.
        None when it can't tell."""
        url = f"http://{self.cfg['hub_host']}:{self.cfg['hub_http_port']}/js/rcInfo.json"
        try:
            with urlopen(url, timeout=0.7) as r:  # the popup waits 2.5 s for all of /status
                info = json.loads(r.read(1_000_000).decode("utf-8", "replace"))
            serial = info.get("serialNumber") if isinstance(info, dict) else None
            if not isinstance(serial, str) or not robotreg.SERIAL_RE.fullmatch(serial):
                return None
            robot = self._registry().by_hub(serial)
        except Exception:  # unreachable, odd reply, robots.json mid-write: say nothing this time
            return None
        return {"name": robot.name, "known": True} if robot else {"name": None, "known": False}

    def _hub_robot(self, register_first: bool) -> tuple[robotreg.Robots, robotreg.Robot]:
        """The robot whose Hub is connected (adb must be connected).

        The first Hub ever becomes a robot named after the Hub. Another Hub the
        repo doesn't know raises new_hub, so the popup can ask whether it's a
        new robot or a new Hub for a robot the team already has.
        """
        serial = self._hub_serial()
        reg = self._registry()
        robot = reg.by_hub(serial)
        if robot is not None:
            return reg, robot
        suggested = reg.unique_name(robotreg.name_from_hub(self._hub_name(), serial))
        if not reg.robots and register_first:
            robot = reg.add(suggested, serial)
            self._write_registry(reg)
            self.log(f"Robots: this Hub is now the robot {robot.name}")
            return reg, robot
        raise HelperError(
            409, "new_hub",
            "This Control Hub hasn't been backed up before. Is it a new robot, or a new Hub for "
            + (" or ".join(reg.names()) if reg.robots else "a robot you have") + "? Pick in the popup. "
            "Nothing was backed up.",
            suggestedName=suggested, robots=reg.names())

    def _robot_named(self, reg: robotreg.Robots, name: Any) -> robotreg.Robot:
        robot = reg.by_name(name) if isinstance(name, str) else None
        if robot is None:
            raise HelperError(404, "unknown_robot", f"No robot named {name!r} in {robotreg.ROBOTS_FILE}.")
        return robot

    def _folder_at(self, commit: str, robot: robotreg.Robot) -> str | None:
        """robot's folder at an older commit (it may have had another name), or None if it had none."""
        then = self._registry().same_robot(self._registry(commit), robot)
        return then.folder if then is not None else None

    def _commit_paths(self, paths: list[str], message: str) -> tuple[bool, str | None, str | None]:
        """Commit only these paths, when they changed."""
        if not paths:
            return False, None, None
        self.git_ok("add", "-A", "--", *paths, what="git add")
        rc, out, err = self.git("diff", "--cached", "--quiet", "--", *paths)
        if rc == 0:
            return False, None, None
        if rc != 1:
            raise HelperError(500, "git_failed", f"git diff failed: {_combined(out, err)}")
        self.git_ok("commit", "-q", "-m", message, "--", *paths, what="git commit")
        short = self.git_ok("rev-parse", "--short", "HEAD", what="git rev-parse")
        return True, short, message

    def _registry_paths(self) -> list[str]:
        return [p for p in (robotreg.ROBOTS_FILE, f"{robotreg.ROBOTS_DIR}/{robotreg.INDEX_FILE}")
                if (self.repo / p).is_file() or self._tracked(p)]

    def _tracked(self, path: str) -> bool:
        return bool(self.git("ls-files", "--", path)[1].strip())

    def assign_hub(self, body: dict) -> dict:
        """The connected Hub is a new robot ({"newRobot": name}) or a new Hub for one ({"robot": name})."""
        new_name, existing = body.get("newRobot"), body.get("robot")
        if (new_name is None) == (existing is None):
            raise HelperError(400, "bad_request", "Send newRobot (a new robot's name) or robot (an existing robot).")
        with self.operation("robots") as record:
            self.connect_adb()
            serial = self._hub_serial()
            reg = self._registry()
            try:
                if new_name is not None:
                    robot = reg.add(new_name, serial)
                    message = f"Add robot {robot.name}"
                else:
                    robot = self._robot_named(reg, existing)
                    reg.add_hub(robot, serial)
                    message = f"{robot.name} has a new Control Hub"
            except robotreg.RobotsError as e:
                raise HelperError(400, "bad_robot_name", str(e)) from e
            self._write_registry(reg)
            committed, commit_hash, _ = self._commit_paths(self._registry_paths(), message)
            self.log(f"Robots: {message}")
            record.update({"success": True, "robot": robot.name, "committed": committed, "commitHash": commit_hash})
            return dict(record)

    def rename_robot(self, body: dict) -> dict:
        """Rename a robot and move its folder, in one commit. Needs no Hub."""
        with self.operation("robots") as record:
            reg = self._registry()
            robot = self._robot_named(reg, body.get("from"))
            old_name = robot.name
            try:
                old = reg.rename(robot, body.get("to"))
            except robotreg.RobotsError as e:
                raise HelperError(400, "bad_robot_name", str(e)) from e
            if robot.name == old_name:
                return {"success": True, "robot": robot.name, "committed": False, "commitHash": None}
            paths = self._registry_paths()
            if (self.repo / robot.folder).exists():
                raise HelperError(409, "bad_robot_name", f"{robot.folder} is already in the robot repo. "
                                  "Pick another name, or move that folder away first.")
            registry_before = {p: (self.repo / p).read_bytes() for p in self._registry_paths()
                               if (self.repo / p).is_file()}
            moved = False
            try:
                if (self.repo / old).exists():
                    # Moved on disk; git add -A then records it as a rename (git mv would
                    # leave the old path matching nothing for git add).
                    (self.repo / old).rename(self.repo / robot.folder)
                    moved = True
                    paths += [p for p in (old, robot.folder) if self._tracked(p) or (self.repo / p).exists()]
                self._write_registry(reg)
                paths = list(dict.fromkeys(paths + self._registry_paths()))
                committed, commit_hash, _ = self._commit_paths(paths, f"Rename robot {old_name} to {robot.name}")
            except (HelperError, OSError) as e:
                # Put everything back, so the repo still matches robots.json.
                self.git("reset", "-q", "--", *paths)
                if moved:
                    with contextlib.suppress(OSError):
                        (self.repo / robot.folder).rename(self.repo / old)
                for p, data in registry_before.items():
                    with contextlib.suppress(OSError):
                        (self.repo / p).write_bytes(data)
                if isinstance(e, HelperError):
                    raise
                raise HelperError(500, "git_failed", f"Could not rename the robot: {e}") from e
            self.log(f"Robots: renamed {old_name} to {robot.name}")
            record.update({"success": True, "robot": robot.name, "committed": committed, "commitHash": commit_hash})
            return dict(record)

    # ---- read-only endpoints -------------------------------------------

    def status(self) -> dict:
        with self._state_lock:
            last = self._last_op
        return {
            "helper": "online",
            "version": VERSION,
            "hubReachable": (reachable := self.hub_reachable(0.8)),
            "robot": self._quick_robot() if reachable else None,
            "busy": self.lock.locked() and self._busy_kind != "hub-status",
            "tokenConfigured": True,
            "lastOperation": last,
            "progress": self.progress(),
        }

    def commits(self, robot_name: str | None = None) -> dict:
        """The last backups: robot_name's only, when given."""
        rc, out, err = self.git("rev-parse", "--verify", "-q", "HEAD")
        if rc != 0:
            rc2, _, err2 = self.git("rev-parse", "--git-dir")
            if rc2 != 0:
                raise HelperError(500, "git_failed", f"Robot repo is not readable: {err2}")
            return {"commits": []}
        paths = []
        if robot_name is not None:
            paths = ["--", *self._robot_named(self._registry(), robot_name).folders()]
        out = self.git_ok("log", "-n", "15", "--pretty=format:%h%x1f%ct%x1f%an%x1f%s", *paths,
                          what="git log")
        commits = []
        for line in out.splitlines():
            parts = line.split("\x1f", 3)
            if len(parts) == 4:
                h, t, a, m = parts
                commits.append({"hash": h.strip(), "time": int(t) if t.isdigit() else None,
                                "author": a.strip(), "message": m.strip()})
        return {"commits": commits}

    def resolve_commit(self, value: Any) -> str:
        h = validate_hash(value)
        rc, out, _ = self.git("rev-parse", "--verify", "-q", f"{h}^{{commit}}")
        if rc != 0 or not out:
            raise HelperError(404, "unknown_commit", f"No commit {h} in the robot repo.")
        return out.strip()

    def _tree_paths(self, full_hash: str, folder: str | None) -> list[str]:
        """Programs and Java in a robot's folder at a commit, as paths inside that folder."""
        if folder is None:
            return []
        rc, out, err = self.git("ls-tree", "-r", "-z", "--name-only", full_hash,
                                "--", f"{folder}/blocks", f"{folder}/java/src", binary=True)
        if rc != 0:
            raise HelperError(500, "git_failed", f"git ls-tree failed: {err}")
        cut = len(folder) + 1
        return [p[cut:] for p in out.decode("utf-8", "surrogateescape").split("\0") if p]

    @staticmethod
    def restorable_files(paths: list[str]) -> list[dict]:
        blocks = [p for p in paths if p.startswith("blocks/") and p.endswith(".blk")]
        java = [p for p in paths if p.startswith("java/src/") and p.endswith(".java")]
        return ([{"path": p, "kind": "blk"} for p in sorted(blocks)]
                + [{"path": p, "kind": "java"} for p in sorted(java)])

    def commit_files(self, value: str, robot_name: str | None = None) -> dict:
        """What can be restored from a backup: robot_name's programs and Java, as they were then."""
        full = self.resolve_commit(value)
        reg = self._registry()
        if robot_name is None:
            if not reg.robots:  # nothing backed up into a robot folder yet
                return {"files": [], "robot": None}
            if len(reg.robots) != 1:
                raise HelperError(400, "pick_robot", "Your team has more than one robot. Join the Hub Wi-Fi of the "
                                  "robot whose files you want, so Salsanator knows which one it is.")
            robot = reg.robots[0]
        else:
            robot = self._robot_named(reg, robot_name)
        return {"files": self.restorable_files(self._tree_paths(full, self._folder_at(full, robot))),
                "robot": robot.name}

    # ---- sync -----------------------------------------------------------

    def _req_bool(self, body: dict, key: str, default: bool) -> bool:
        v = body.get(key, default)
        if not isinstance(v, bool):
            raise HelperError(400, "bad_request", f"{key} must be true or false.")
        return v

    def _req_str(self, body: dict, key: str, default: str) -> str:
        v = body.get(key)
        if v is None:
            return default
        if not isinstance(v, str):
            raise HelperError(400, "bad_request", f"{key} must be a string.")
        return v.strip() or default

    def sync(self, body: dict) -> dict:
        note = validate_note(body.get("note"))
        status = validate_status(body.get("status"))
        push = self._req_bool(body, "push", self.cfg["auto_push"])
        auto_wifi = self._req_bool(body, "autoWifi", self.cfg["auto_wifi"])
        hub_ssid = self._req_str(body, "hubSsid", self.cfg["hub_ssid"])
        internet_ssid = self._req_str(body, "internetSsid", self.cfg["internet_ssid"])
        programs = validate_blocks_programs(body.get("blocksPrograms"))
        expected = body.get("robot")  # the robot the popup showed when the student clicked
        if expected is not None and not isinstance(expected, str):
            raise HelperError(400, "bad_request", "robot must be a robot's name.")
        if programs is not None:
            label = ", ".join(programs) or "Java"
            note = f"{label}: {note}"

        with self.operation("sync") as record:
            self.log(f"Sync started: {note} - {status}")
            push_steps = (["joining_internet_wifi", "pushing", "back_to_robot_wifi"]
                          if auto_wifi and internet_ssid else ["pushing"])
            draw = self.cfg["blocks_pictures"]
            self.plan(["copying"] + (["drawing"] if draw else []) + ["saving"]
                      + (push_steps if push else []))
            self.ensure_hub(auto_wifi, hub_ssid)
            self.step("copying")
            self.connect_adb()
            reg, robot = self._hub_robot(register_first=True)
            if expected is not None and expected.casefold() != robot.name.casefold():
                raise HelperError(
                    409, "wrong_robot",
                    f"The laptop is now on {robot.name}'s Hub, not {expected}'s. Check which robot your "
                    "note is about, then click Back Up again. Nothing was backed up.", robot=robot.name)
            base = self.repo / robot.folder
            if len(reg.robots) > 1:  # say whose backup it is in the team's history
                note = f"{robot.name}: {note}"
            self.backups.mkdir(parents=True, exist_ok=True)
            ts = make_timestamp()
            dest = unique_backup_dir(self.backups, ts)
            dest.mkdir(parents=True)
            ok = False
            try:
                (dest / "java").mkdir()
                for remote, into in ((HUB_BLOCKS, dest), (HUB_JAVA_SRC, dest / "java")):
                    rc, out, err = self.adb("pull", remote, str(into))
                    local = into / remote.rsplit("/", 1)[1]
                    if rc != 0 or not local.is_dir():
                        raise HelperError(
                            502, "adb_failed",
                            f"adb pull {remote} failed: {_combined(out, err) or f'exit {rc}'}. "
                            "Nothing was committed.")
                if programs:
                    missing = [n for n in programs if not (dest / "blocks" / f"{n}.blk").is_file()]
                    if missing:
                        raise HelperError(
                            404, "program_not_found",
                            "Not on the Hub: " + ", ".join(missing)
                            + ". Save it in the Blocks editor first. Nothing was committed.")
                configs = self._pull_robot_config(dest) if self.cfg["robot_config"] else None
                browser = self._copy_editor_files() if draw else None
                files = self._mirror_into_repo(dest, base, programs)
                if configs is not None:
                    files += self._mirror_robot_config(dest / "config", base, configs)
                if draw:
                    self.step("drawing")
                    picture_result = self._update_pictures(robot.folder, programs, browser)
                self.step("saving")
                self._write_registry(reg)  # robots/README.md links the pages once they exist
                committed, commit_hash, message = self._commit(robot.folder, f"{note} - {status}")
                pushed, push_error = False, None
                if push:
                    pushed, push_error = self._push(auto_wifi, hub_ssid, internet_ssid)
                    if committed and pushed:  # the rebase may have moved the commit
                        commit_hash = self.git_ok("rev-parse", "--short", "HEAD",
                                                  what="git rev-parse")
                ok = True
            finally:
                if not ok:  # a failed or partial pull must not push good backups out
                    with contextlib.suppress(OSError):
                        _rmtree(dest)
                self._prune_backups()
            record.update({
                "success": True,
                "timestamp": dest.name,
                "filesTransferred": files,
                "committed": committed,
                "commitHash": commit_hash,
                "commitMessage": message,
                "pushed": pushed,
                "pushError": push_error,
                "blocksPrograms": programs,
                "pictures": picture_result if draw else None,
                "robot": robot.name,
            })
            self.log(f"Sync done: {files} files, committed={committed}, pushed={pushed}")
            return dict(record)

    def _mirror_into_repo(self, pulled: Path, base: Path, programs: list[str] | None = None) -> int:
        """Copy the kept pulled files into the robot's folder (base) in the robot repo.

        java/ is always replaced as a whole. blocks/ is replaced as a whole when
        programs is None; otherwise only those programs' .blk and .js change and
        every other Blocks program in the repo stays as last committed.
        Returns how many files were copied in.
        """
        copied = 0
        if programs is not None:
            try:
                (base / "blocks").mkdir(parents=True, exist_ok=True)
                for prog in programs:
                    for suffix in BLOCKS_KEEP_SUFFIXES:
                        src = pulled / "blocks" / f"{prog}{suffix}"
                        dst = base / "blocks" / f"{prog}{suffix}"
                        if src.is_file():
                            shutil.copy2(src, dst)
                            copied += 1
                        elif dst.exists():
                            dst.unlink()
            except OSError as e:
                raise HelperError(500, "git_failed", f"Could not update blocks/ in the robot repo: {e}") from e
        for name in ("blocks", "java") if programs is None else ("java",):
            target = base / name
            try:
                _rmtree(target)
                target.mkdir(parents=True)
                for src in sorted((pulled / name).rglob("*")):
                    rel = src.relative_to(pulled).as_posix()
                    if src.is_file() and keep_in_repo(rel):
                        dst = base / rel
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(src, dst)
                        copied += 1
            except OSError as e:
                raise HelperError(500, "git_failed",
                                  f"Could not update {target} in the robot repo: {e}") from e
        return copied

    # ---- robot configurations ------------------------------------------

    def _pull_robot_config(self, dest: Path) -> list[str] | None:
        try:
            return self._pull_robot_config_files(dest)
        except Exception as e:  # never cost the student their backup
            self.log(f"Robot configuration: {e!r}")
            return None

    def _pull_robot_config_files(self, dest: Path) -> list[str] | None:
        """Copy the Hub's robot configurations (/sdcard/FIRST/*.xml with a <Robot> root) into dest/config.

        Returns the configuration file names, or None when they couldn't be
        read (the repo's copies are then left as they were). Never fails the backup.
        """
        try:
            names = self._list_remote_dir(HUB_FIRST)
        except HelperError as e:
            self.log(f"Robot configuration: {e.message}")
            return None
        folder = dest / "config"
        folder.mkdir(exist_ok=True)
        kept = []
        for name in sorted(names or ()):
            if not name.lower().endswith(".xml") or "/" in name:
                continue
            rc, out, err = self.adb("pull", f"{HUB_FIRST}/{name}", str(folder / name))
            if rc != 0 or not (folder / name).is_file():
                self.log(f"Robot configuration: could not copy {name}: {_combined(out, err) or f'exit {rc}'}")
                return None
            if pictures.is_robot_config((folder / name).read_bytes()):
                kept.append(name)
        active = self._active_config_name()
        if active is not None:
            (folder / pictures.ACTIVE_CONFIG_FILE).write_text(active + "\n", encoding="utf-8")
        return kept

    def _active_config_name(self) -> str | None:
        """The Hub's active configuration name (the Blocks editor asks the Hub the same way)."""
        url = f"http://{self.cfg['hub_host']}:{self.cfg['hub_http_port']}/get_config_name"
        try:
            req = Request(url, data=b"", method="POST",
                          headers={"Content-Type": "application/x-www-form-urlencoded"})
            with urlopen(req, timeout=5) as r:
                name = r.read(512).decode("utf-8", "replace").strip()
        except Exception as e:  # http.client errors aren't OSErrors
            self.log(f"Robot configuration: could not ask the Hub which configuration is active: {e}")
            return None
        return name if name and "\n" not in name and "<" not in name else None

    def _mirror_robot_config(self, pulled: Path, base: Path, names: list[str]) -> int:
        target = base / pictures.CONFIG_DIR
        try:
            if target.is_dir():
                for old in target.glob("*.xml"):
                    if old.name not in names:
                        old.unlink()
            if names:
                target.mkdir(parents=True, exist_ok=True)
            for name in names:
                shutil.copy2(pulled / name, target / name)
            active = pulled / pictures.ACTIVE_CONFIG_FILE
            if names and active.is_file():
                shutil.copy2(active, target / pictures.ACTIVE_CONFIG_FILE)
            elif not names:
                with contextlib.suppress(FileNotFoundError):
                    (target / pictures.ACTIVE_CONFIG_FILE).unlink()
        except OSError as e:
            self.log(f"Robot configuration: could not update {target}: {e}")
            return 0
        return len(names)

    # ---- pictures of Blocks programs ------------------------------------

    def _copy_editor_files(self) -> tuple[str, str] | None:
        """While on the Hub's Wi-Fi, refresh the cached Blocks editor files used to draw pictures.

        Returns the browser to draw with, or None. Never fails the backup.
        """
        browser = pictures.find_browser(self.cfg["picture_browser"])
        if browser is None:
            self.log("Pictures: no Chrome, Edge, Brave or Firefox found, so no pictures this time")
            return None
        try:
            self.editor.fetch(self.cfg["hub_host"], self.cfg["hub_http_port"])
        except Exception as e:  # a bad reply from the Hub too (http.client.IncompleteRead)
            note = "using the copy from last time" if self.editor.ready() else "no pictures this time"
            self.log(f"Pictures: could not copy the Blocks editor files from the Hub ({e}); {note}")
        return browser

    def _changed_blocks(self, folder: str) -> set[str]:
        """The robot's programs whose .blk differs from the last commit (new ones included)."""
        # binary: the text form is stripped, which would cut the leading space of " M blocks/A.blk".
        blocks = f"{folder}/blocks/"
        rc, out, _ = self.git("status", "--porcelain", "-z", "--untracked-files=all", "--", blocks,
                              binary=True)
        if rc != 0:
            return set()
        changed = set()
        for entry in out.decode("utf-8", "replace").split("\0"):
            path = entry[3:] if len(entry) > 3 else ""
            if path.startswith(blocks) and path.endswith(".blk") and "/" not in path[len(blocks):]:
                changed.add(path[len(blocks):-len(".blk")])
        return changed

    def _update_pictures(self, folder: str, programs: list[str] | None, browser: tuple[str, str] | None) -> dict:
        """Draw pictures for the robot's new or changed Blocks programs and rewrite its blocks-docs/.

        Never fails the backup.
        """
        result: dict[str, Any] = {"drawn": [], "failed": {}, "skipped": None}
        base = self.repo / folder
        try:
            blocks = base / "blocks"
            pics = base / pictures.PICTURES_DIR
            ext = pictures.PICTURE_FORMATS[self.cfg["picture_format"]]
            names = sorted(p.stem for p in blocks.glob("*.blk")) if blocks.is_dir() else []

            def drop(name: str) -> None:  # an old picture would show code that has changed
                for old in pictures.PICTURE_EXTS:
                    with contextlib.suppress(FileNotFoundError):
                        (pics / f"{name}.{old}").unlink()

            if pics.is_dir():
                # Deleted programs lose their picture; pictures in another format are
                # redrawn in this one (after picture_format changes).
                for pic in pics.iterdir():
                    if pic.suffix[1:] in pictures.PICTURE_EXTS and (pic.stem not in names or pic.suffix != f".{ext}"):
                        pic.unlink()
            candidates = names if programs is None else [n for n in programs if n in names]
            changed = self._changed_blocks(folder)
            todo = [n for n in candidates if n in changed or not (pics / f"{n}.{ext}").is_file()]
            if todo and (browser is None or not self.editor.ready()):
                for name in todo:
                    drop(name)
            if todo and browser is None:
                result["skipped"] = "No Chrome, Edge, Brave or Firefox was found to draw with."
            elif todo and not self.editor.ready():
                result["skipped"] = ("The Blocks editor files haven't been copied from the Hub yet. "
                                     "Pictures are drawn at the next backup made on the Hub's Wi-Fi.")
            elif todo:
                self.log(f"Pictures: drawing {len(todo)} program(s) with {browser[1]}")
                job = self.drawer.draw(blocks, todo, browser, self.cfg["cache_dir"],
                                       self.cfg["picture_timeout_s"], self.cfg["picture_format"])
                pics.mkdir(parents=True, exist_ok=True)
                for name, data in job.pictures.items():
                    (pics / f"{name}.{ext}").write_bytes(data)
                    result["drawn"].append(name)
                result["failed"] = {n: job.errors.get(n) or job.error or "not drawn"
                                    for n in todo if n not in job.pictures}
                for name in result["failed"]:
                    drop(name)
                if job.error:
                    result["skipped"] = f"Drawing stopped: {job.error}"
                for name, why in result["failed"].items():
                    self.log(f"Pictures: {name} not drawn: {why}")
        except Exception as e:  # a picture problem must never cost the student their backup
            self.log(f"Pictures: {e!r}")
            result["skipped"] = f"Pictures failed: {e}"
        try:  # the pages still show everything else when pictures fail
            pictures.update_docs(base)
        except Exception as e:
            self.log(f"Pages of Blocks programs: {e!r}")
        return result

    def _commit(self, folder: str, message: str) -> tuple[bool, str | None, str | None]:
        """Commit the robot's folder (its programs, Java, pages, configurations) and robots.json."""
        core = [f"{folder}/blocks", f"{folder}/java"]
        names = list(core)
        if self.cfg["robot_config"]:
            names.append(f"{folder}/{pictures.CONFIG_DIR}")
        if self.cfg["blocks_pictures"]:
            names.append(f"{folder}/{pictures.DOCS_DIR}")
        tracked = self.git_ok("ls-files", "-z", "--", *names, what="git ls-files")
        paths = []
        for name in names:
            target = self.repo / name
            has_files = target.is_file() or (target.is_dir() and any(p.is_file() for p in target.rglob("*")))
            was_tracked = any(t == name or t.startswith(name + "/") for t in tracked.split("\0") if t)
            if not was_tracked and name not in core and has_files and \
                    self.git("check-ignore", "-q", "--", name)[0] == 0:
                continue  # the team's .gitignore leaves it out; git add would fail on it
            if has_files or was_tracked:
                paths.append(name)
        return self._commit_paths(paths + self._registry_paths(), message)

    def _push(self, auto_wifi: bool, hub_ssid: str, internet_ssid: str) -> tuple[bool, str | None]:
        branch = self._current_branch()
        if not branch:
            return False, "The robot repo is on a detached HEAD, so there is no branch to push. Check out a branch first."
        with self._internet_wifi(auto_wifi, hub_ssid, internet_ssid) as wifi_error:
            if wifi_error:
                return False, wifi_error
            self.step("pushing")
            no_prompt = {"GIT_TERMINAL_PROMPT": "0"}
            caught_up, why, _ = self._catch_up_with_origin(branch, no_prompt)
            if not caught_up:
                return False, why
            rc, out, err = self.git("push", "origin", f"HEAD:{branch}", env=no_prompt)
            if rc != 0:
                return False, _combined(out, err) or f"git push exited {rc}"
            return True, None

    def _catch_up_with_origin(self, branch: str, env: dict) -> tuple[bool, str | None, str | None]:
        """Put this laptop's unpushed backups on top of what teammates pushed.

        Another laptop may have pushed backups since this one last pulled, and
        a plain push would then be rejected. Fetch the branch and rebase onto
        it. A branch that is not on GitHub yet (first push) needs nothing. If
        the rebase stops on a conflict it is aborted, so the repo is exactly as
        before and every backup is still in it.
        Returns (ok, error, the fetched commit or None when there was none).
        """
        rc, out, err = self.git("fetch", "origin", branch, env={**env, "LC_ALL": "C"})
        if rc != 0:
            text = _combined(out, err)
            if "couldn't find remote ref" in text.lower():
                return True, None, None
            return False, text or f"git fetch exited {rc}", None
        fetched = self.git_ok("rev-parse", "FETCH_HEAD", what="git rev-parse")
        rc, _, _ = self.git("rev-parse", "--verify", "-q", "HEAD")
        if rc != 0:  # nothing committed here yet: start from what teammates pushed
            rc, out, err = self.git("checkout", "-q", "-B", branch, fetched)
            if rc != 0:
                return False, _combined(out, err) or f"git checkout exited {rc}", fetched
            return True, None, fetched
        rc, _, _ = self.git("merge-base", "--is-ancestor", fetched, "HEAD")
        if rc == 0:
            return True, None, fetched
        rc, out, err = self.git("rebase", "--autostash", fetched, env=env)
        for _ in range(100):  # one round per replayed commit that changed robots.json
            if rc == 0 or not self._merge_robots_files():
                break
            rc, out, err = self.git("rebase", "--continue", env={**env, "GIT_EDITOR": "true"})
        if rc == 0:
            self.log("Got teammates' backups from GitHub.")
            return True, None, fetched
        self.git("rebase", "--abort")
        return False, (
            "A teammate pushed a backup that changes the same lines as yours, so "
            "Git can't combine them on its own. Your backup is still saved on "
            "this laptop. Ask a mentor to run 'git pull --rebase' in the robot "
            "code folder, fix the conflict, then 'git push'. "
            f"Git said: {_combined(out, err) or f'rebase exited {rc}'}"), fetched

    def _merge_robots_files(self) -> bool:
        """Mid-rebase: if robots.json and robots/README.md are the only conflicts, merge them.

        Two laptops that each backed up a new robot (or a new Hub) before pulling
        both changed robots.json. Returns False for any other conflict.
        """
        rc, out, _ = self.git("diff", "--name-only", "--diff-filter=U", "-z", binary=True)
        conflicted = {p for p in out.decode("utf-8", "surrogateescape").split("\0") if p} if rc == 0 else set()
        listing = f"{robotreg.ROBOTS_DIR}/{robotreg.INDEX_FILE}"
        if not conflicted or not conflicted <= {robotreg.ROBOTS_FILE, listing}:
            return False

        def side(stage: int) -> robotreg.Robots:
            rc, text, _ = self.git("show", f":{stage}:{robotreg.ROBOTS_FILE}")
            return robotreg.Robots.loads(text if rc == 0 else None)

        try:
            # In a rebase, stage 2 is what's already on GitHub and stage 3 this laptop's commit.
            merged = robotreg.merge(side(2), side(3)) if robotreg.ROBOTS_FILE in conflicted else self._registry()
            self._write_registry(merged)
        except (robotreg.RobotsError, HelperError) as e:
            self.log(f"Robots: could not merge {robotreg.ROBOTS_FILE}: {e}")
            return False
        self.git_ok("add", "--", robotreg.ROBOTS_FILE, listing, what="git add")
        self.log(f"Robots: combined this laptop's {robotreg.ROBOTS_FILE} with a teammate's")
        return True

    @contextlib.contextmanager
    def _internet_wifi(self, auto_wifi: bool, hub_ssid: str, internet_ssid: str):
        """Hop to the internet Wi-Fi for GitHub when asked, and back to the Hub after.

        Yields None, or the reason the switch failed.
        """
        switched = False
        try:
            if auto_wifi and internet_ssid:
                self.step("joining_internet_wifi")
                # Close the adb link first. Leaving the Hub's Wi-Fi with it open can leave
                # the Hub's side stuck "offline" until the Hub is turned off and on.
                run_cmd([self.cfg["adb_path"], "disconnect", self.adb_target],
                        timeout=self.cfg["command_timeout_s"])
                ok, detail = self.switch_wifi(internet_ssid)
                switched = True
                if not ok:
                    yield f"Could not switch Wi-Fi to '{internet_ssid}': {detail}"
                    return
                time.sleep(self.cfg["push_wait_s"])
            yield None
        finally:
            if switched and hub_ssid:
                self.step("back_to_robot_wifi")
                self.switch_wifi(hub_ssid)

    def _current_branch(self) -> str | None:
        rc, branch, _ = self.git("symbolic-ref", "--short", "-q", "HEAD")
        return branch if rc == 0 and branch else None

    def pull(self, body: dict) -> dict:
        """Get teammates' backups from GitHub, so the restore list has them."""
        auto_wifi = self._req_bool(body, "autoWifi", self.cfg["auto_wifi"])
        hub_ssid = self._req_str(body, "hubSsid", self.cfg["hub_ssid"])
        internet_ssid = self._req_str(body, "internetSsid", self.cfg["internet_ssid"])
        with self.operation("pull") as record:
            self.plan(["joining_internet_wifi", "getting_changes", "back_to_robot_wifi"]
                      if auto_wifi and internet_ssid else ["getting_changes"])
            branch = self._current_branch()
            if not branch:
                raise HelperError(409, "pull_failed",
                                  "The robot repo is on a detached HEAD. Check out a branch first.")
            rc, _, _ = self.git("remote", "get-url", "origin")
            if rc != 0:
                raise HelperError(409, "pull_failed",
                                  "The robot repo isn't connected to GitHub (it has no 'origin'), "
                                  "so there are no teammates' backups to get.")
            rc, before, _ = self.git("rev-parse", "--verify", "-q", "HEAD")
            before = before if rc == 0 else None
            self.log("Getting teammates' backups from GitHub")
            with self._internet_wifi(auto_wifi, hub_ssid, internet_ssid) as wifi_error:
                if wifi_error:
                    raise HelperError(502, "pull_failed", wifi_error)
                self.step("getting_changes")
                ok, why, fetched = self._catch_up_with_origin(branch, {"GIT_TERMINAL_PROMPT": "0"})
            if not ok:
                raise HelperError(502, "pull_failed", why)
            new = 0
            if fetched:
                args = ["rev-list", "--count", fetched] + ([f"^{before}"] if before else [])
                new = int(self.git_ok(*args, what="git rev-list") or 0)
            record.update({"success": True, "newBackups": new})
            self.log(f"Got {new} new backup(s) from GitHub")
            return dict(record)

    def _prune_backups(self) -> None:
        try:
            names = [p.name for p in self.backups.iterdir() if p.is_dir()]
        except OSError:
            return
        for name in backups_to_prune(names, self.cfg["backup_keep"]):
            try:
                _rmtree(self.backups / name)
            except OSError as e:
                self.log(f"Could not delete old backup {name}: {e}")

    # ---- restore --------------------------------------------------------

    def restore(self, body: dict) -> dict:
        raw_hash = validate_hash(body.get("commitHash"))
        prefix = validate_prefix(body.get("newName"))
        files = body.get("files")
        if not isinstance(files, list) or not files or not all(isinstance(f, str) for f in files):
            raise HelperError(400, "bad_request", "Pick at least one file to restore.")
        files = list(dict.fromkeys(files))
        auto_wifi = self._req_bool(body, "autoWifi", self.cfg["auto_wifi"])
        hub_ssid = self._req_str(body, "hubSsid", self.cfg["hub_ssid"])
        picked_robot = body.get("robot")
        if picked_robot is not None and not isinstance(picked_robot, str):
            raise HelperError(400, "bad_request", "robot must be a robot's name.")

        with self.operation("restore") as record:
            full = self.resolve_commit(raw_hash)
            self.ensure_hub(auto_wifi, hub_ssid)
            self.connect_adb()
            try:
                _, robot = self._hub_robot(register_first=False)
            except HelperError as e:
                if e.code != "new_hub":
                    raise
                raise HelperError(409, "new_hub",
                                  "This Control Hub hasn't been backed up yet, so Salsanator doesn't know "
                                  "which robot it is. Back it up once first. Nothing was changed.", **e.extra)
            if picked_robot is not None and picked_robot.casefold() != robot.name.casefold():
                raise HelperError(
                    409, "wrong_robot",
                    f"This is {robot.name}'s Control Hub, but you picked a backup of {picked_robot}. "
                    f"Join {picked_robot}'s Hub Wi-Fi, or pick a backup of {robot.name}. Nothing was changed.",
                    robot=robot.name)
            folder = self._folder_at(full, robot)
            tree = self._tree_paths(full, folder)
            available = {f["path"] for f in self.restorable_files(tree)}
            bad = [f for f in files if f not in available]
            if bad:
                raise HelperError(400, "bad_request",
                                  "These files are not restorable from that commit: " + ", ".join(bad))
            # A Blocks program runs from its generated .js, so it travels with
            # its .blk; the .js does not name the program, so renaming the file
            # is enough.
            in_tree = set(tree)
            with_js = []
            for path in files:
                with_js.append(path)
                if path.startswith("blocks/") and path.endswith(".blk"):
                    js = path[:-len(".blk")] + ".js"
                    if js in in_tree and js not in files:
                        with_js.append(js)
            files = with_js

            # Plan: (source path, remote dir, original file name, new file name)
            plan = []
            for path in files:
                rel = path.split("/", 1)[1]  # blocks/X.blk -> X.blk ; java/src/a/X.java -> src/a/X.java
                base = HUB_BLOCKS if path.startswith("blocks/") else HUB_JAVA
                rdir, _, fname = (base + "/" + rel).rpartition("/")
                plan.append((path, rdir, fname, joined_name(prefix, fname)))

            contents: dict[str, bytes] = {}
            for path, *_ in plan:
                rc, data, err = self.git("cat-file", "blob", f"{full}:{folder}/{path}", binary=True)
                if rc != 0:
                    raise HelperError(500, "git_failed", f"Could not read {path}: {err}")
                contents[path] = data

            java_src = {path: contents[path].decode("utf-8", "surrogateescape")
                        for path, _, fname, _ in plan if fname.endswith(".java")}
            renamed = rename_java_sources(java_src, prefix) if prefix else java_src
            java_rewritten = []
            for path, _, _, new in plan:
                if path in renamed and renamed[path] != java_src[path]:
                    contents[path] = renamed[path].encode("utf-8", "surrogateescape")
                    java_rewritten.append(new)

            missing_dirs = set()
            clashes = []
            for rdir in sorted({p[1] for p in plan}):
                existing = self._list_remote_dir(rdir)
                if existing is None:
                    missing_dirs.add(rdir)
                    continue
                # The Hub's /sdcard is case-insensitive, so Test_X and test_X clash.
                existing_lower = {e.lower() for e in existing}
                clashes += [new for _, d, _, new in plan if d == rdir and new.lower() in existing_lower]
            if clashes:
                raise HelperError(
                    409, "name_collision",
                    "These files already exist on the Hub: " + ", ".join(clashes)
                    + (". Pick a different name prefix." if prefix else
                       ". Restoring with the original names never replaces a program; use a name prefix instead.")
                    + " Nothing was changed.",
                    collisions=clashes)

            restored: list[str] = []
            with tempfile.TemporaryDirectory(prefix="ftc-restore-") as tmp:
                for rdir in sorted(missing_dirs):
                    rc, out, err = self.adb("shell", "mkdir", "-p", shlex.quote(rdir))
                    if rc != 0:
                        raise HelperError(502, "push_failed",
                                          f"Could not create {rdir} on the Hub: {_combined(out, err)}",
                                          restoredFiles=restored)
                for i, (path, rdir, _, new) in enumerate(plan):
                    local = Path(tmp) / str(i) / new
                    local.parent.mkdir(parents=True)
                    local.write_bytes(contents[path])
                    rc, out, err = self.adb("push", str(local), f"{rdir}/{new}")
                    if rc != 0:
                        raise HelperError(
                            502, "push_failed",
                            f"adb push of {new} failed: {_combined(out, err) or f'exit {rc}'}. "
                            f"{len(restored)} of {len(plan)} files were restored before the failure.",
                            restoredFiles=restored)
                    restored.append(new)

            record.update({
                "success": True,
                "robot": robot.name,
                "restoredCount": len(restored),
                "restoredFiles": restored,
                "javaRenamed": java_rewritten,
            })
            self.log(f"Restore done: {', '.join(restored)}")
            return dict(record)

    # ---- hub status -----------------------------------------------------

    def _last_backup(self, *paths: str) -> dict | None:
        if not paths:
            return None
        rc, out, _ = self.git("log", "-1", "--format=%h|%ct", "--", *paths)
        if rc != 0 or "|" not in out:
            return None
        h, t = out.strip().split("|", 1)
        return {"hash": h, "time": int(t) if t.isdigit() else None}

    def _head_blobs(self, *paths: str) -> dict[str, str]:
        rc, _, _ = self.git("rev-parse", "--verify", "-q", "HEAD")
        if rc != 0 or not paths:
            return {}
        rc, out, err = self.git("ls-tree", "-r", "-z", "HEAD", "--", *paths, binary=True)
        if rc != 0:
            raise HelperError(500, "git_failed", f"git ls-tree failed: {err}")
        blobs = {}
        for entry in out.decode("utf-8", "surrogateescape").split("\0"):
            if "\t" in entry:
                meta, path = entry.split("\t", 1)
                blobs[path] = meta.split()[2]
        return blobs

    @staticmethod
    def _matches(local: dict[str, bytes], committed: dict[str, str]) -> bool:
        if set(local) != set(committed):
            return False
        return all(committed[p] in git_blob_ids(data) for p, data in local.items())

    def hub_status(self, body: dict) -> dict:
        """Compare the Hub with the last backup, without committing anything.

        Answers: is this Blocks program (and all of java/src) the same on the
        Hub as in the last commit, and when was that commit.
        """
        prog = body.get("blocksProgram")
        if prog is not None and (not isinstance(prog, str) or not BLOCKS_NAME_RE.match(prog)):
            raise HelperError(400, "bad_request", "blocksProgram must be a Blocks program name.")
        with self.operation("hub-status", record_result=False):
            self.connect_adb()
            try:
                reg, robot = self._hub_robot(register_first=False)
                folder: str | None = robot.folder
                robot_info: dict = {"name": robot.name, "known": True}
            except HelperError as e:
                if e.code != "new_hub":
                    raise
                folder = None  # nothing of this Hub's is backed up yet
                robot_info = {"name": None, "known": False, "suggestedName": e.extra["suggestedName"],
                              "robots": e.extra["robots"]}

            def inside(*rel: str) -> list[str]:  # paths in the robot's folder
                return [f"{folder}/{r}" for r in rel] if folder else []

            def blobs(*rel: str) -> dict[str, str]:  # last commit's blobs, by path in the folder
                cut = len(folder) + 1 if folder else 0
                return {p[cut:]: b for p, b in self._head_blobs(*inside(*rel)).items()}

            with tempfile.TemporaryDirectory(prefix="ftc-status-") as tmp:
                tmp_path = Path(tmp)
                (tmp_path / "java").mkdir()
                rc, out, err = self.adb("pull", HUB_JAVA_SRC, str(tmp_path / "java"))
                if rc != 0:
                    raise HelperError(502, "adb_failed", f"adb pull {HUB_JAVA_SRC} failed: {_combined(out, err)}")
                java_local = {}
                for f in sorted((tmp_path / "java").rglob("*")):
                    rel = f.relative_to(tmp_path).as_posix()
                    if f.is_file() and keep_in_repo(rel):
                        java_local[rel] = f.read_bytes()
                result: dict = {
                    "java": {
                        "matchesBackup": self._matches(java_local, blobs("java")),
                        "lastBackup": self._last_backup(*inside("java")),
                    },
                    "blocks": None,
                }
                if prog is not None:
                    (tmp_path / "blocks").mkdir()
                    local = {}
                    for suffix in BLOCKS_KEEP_SUFFIXES:
                        remote = f"{HUB_BLOCKS}/{prog}{suffix}"
                        rc, _, _ = self.adb("pull", remote, str(tmp_path / "blocks" / f"{prog}{suffix}"))
                        f = tmp_path / "blocks" / f"{prog}{suffix}"
                        if rc == 0 and f.is_file():
                            local[f"blocks/{prog}{suffix}"] = f.read_bytes()
                    paths = [f"blocks/{prog}{s}" for s in BLOCKS_KEEP_SUFFIXES]
                    committed = {p: b for p, b in blobs(*paths).items() if p in paths}
                    result["blocks"] = {
                        "name": prog,
                        "onHub": f"blocks/{prog}.blk" in local,
                        "matchesBackup": bool(local) and self._matches(local, committed),
                        "lastBackup": self._last_backup(*inside(*paths)),
                    }
                result["github"] = self._github_state()
                result["robot"] = robot_info
        return result

    def _github_state(self) -> dict:
        """How many backups on this laptop GitHub doesn't have yet.

        Counts against origin's copy of the branch as of the last push or fetch,
        so it needs no internet. unpushed is None when the branch was never on
        GitHub (or there is no origin): nothing is there yet.
        """
        branch = self._current_branch()
        if not branch:
            return {"unpushed": None}
        rc, out, _ = self.git("rev-list", "--count", f"refs/remotes/origin/{branch}..HEAD")
        if rc != 0 or not out.strip().isdigit():
            return {"unpushed": None}
        return {"unpushed": int(out.strip())}

    def _list_remote_dir(self, rdir: str) -> set[str] | None:
        """Names in a Hub folder, or None if the folder does not exist."""
        rc, out, err = self.adb("shell", "ls", "-1", shlex.quote(rdir))
        text = _combined(out, err)
        if rc != 0:
            if "No such file" in text:
                return None
            raise HelperError(502, "adb_failed", f"Could not list {rdir} on the Hub: {text or f'exit {rc}'}")
        return {line.strip() for line in out.splitlines() if line.strip()}


# --------------------------------------------------------------------------
# First-run setup and pairing (driven by the extension's onboarding page)
# --------------------------------------------------------------------------
#
# With no usable config.local.json the helper still starts, in setup mode: it
# answers /status with setupNeeded, and the extension's onboarding page asks the
# student for the few things only they know (which folder holds the robot code,
# the Wi-Fi names) and POSTs them to /setup. The helper then makes the token
# itself, writes the config, pins the extension's origin, and hands the token
# back, so nobody copies or pastes it. A pinned extension can fetch the token
# again from /pair (after a reinstall or cleared storage, say). A different
# extension, or a copy loaded from a new folder, can only pair after the helper
# is restarted with --pair.

REPO_SCAN_SKIP = {"node_modules", "Library", "AppData", "Applications", "Pictures", "Music",
                  "Movies", "Videos", "OneDrive", "snap", "venv", ".venv", "build", "Downloads"}
REPO_SCAN_MAX_DIRS = 600
GITHUB_URL_RE = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
# Where Android Studio puts adb when the student did not add it to PATH.
ADB_SPOTS = (
    "~/AppData/Local/Android/Sdk/platform-tools/adb.exe",
    "~/Library/Android/sdk/platform-tools/adb",
    "~/Android/Sdk/platform-tools/adb",
    "/opt/homebrew/bin/adb",
    "/usr/local/bin/adb",
)
GIT_SPOTS = ("C:/Program Files/Git/cmd/git.exe", "/opt/homebrew/bin/git", "/usr/local/bin/git",
             "/usr/bin/git")


# What macOS networksetup prints, with exit code 0, when it could not join.
WIFI_FAILED_RE = re.compile(r"^(Failed to join network|Could not find network)", re.MULTILINE)


def _wifi_tool(name: str, tool_dir: str) -> str:
    if tool_dir:
        return shutil.which(name, path=tool_dir) or str(Path(tool_dir) / name)
    return name


def current_ssid(raw: dict, plat: str = sys.platform) -> str | None:
    """The Wi-Fi network this laptop is on now, or None if it can't tell."""
    tool_dir = raw.get("wifi_tool_dir") or ""
    if plat == "win32":
        cmd = [_wifi_tool("netsh", tool_dir), "wlan", "show", "interfaces"]
        pattern = r"^\s*SSID\s*:\s*(.+?)\s*$"
    elif plat == "darwin":
        dev = raw.get("macos_wifi_device") or "en0"
        found = _ssid_from([_wifi_tool("networksetup", tool_dir), "-getairportnetwork", dev],
                           r"^Current Wi-Fi Network:\s*(.+?)\s*$")
        if found:
            return found
        # macOS 15 answers "not associated" above even when it is joined;
        # ipconfig still names the network unless macOS redacts it too.
        found = _ssid_from([_wifi_tool("ipconfig", tool_dir), "getsummary", dev],
                           r"^\s*SSID\s*:\s*(.+?)\s*$")
        return None if found == "<redacted>" else found
    elif plat.startswith("linux"):
        cmd = [_wifi_tool("nmcli", tool_dir), "-t", "-f", "active,ssid", "device", "wifi"]
        pattern = r"^yes:(.+?)\s*$"
    else:
        return None
    return _ssid_from(cmd, pattern)


def _ssid_from(cmd: list[str], pattern: str) -> str | None:
    rc, out, _ = run_cmd(cmd, timeout=10)
    if rc != 0 or not isinstance(out, str):
        return None
    m = re.search(pattern, out, re.MULTILINE)
    return m.group(1) if m else None


def _find_program(configured: str, spots: tuple[str, ...]) -> str | None:
    found = shutil.which(configured)
    if found:
        return found
    if configured not in ("adb", "git"):  # an explicit path that doesn't exist
        return None
    for spot in spots:
        p = Path(spot).expanduser()
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    return None


def _looks_like_robot_code(folder: Path) -> bool:
    return any((folder / sub).is_dir() for sub in ("TeamCode", "blocks", "java/src")) or \
        bool(re.search(r"ftc|robot", folder.name, re.IGNORECASE))


def find_repos(roots: list[Path], skip: Path | None, git: str) -> list[dict]:
    """Git repos up to two folders below each root, robot-looking ones first."""
    seen: set[Path] = set()
    found: list[Path] = []
    budget = REPO_SCAN_MAX_DIRS

    def visit(folder: Path, depth: int) -> None:
        nonlocal budget
        if budget <= 0:
            return
        budget -= 1
        try:
            if (folder / ".git").exists():
                real = folder.resolve()
                if real not in seen and (skip is None or real != skip.resolve()):
                    seen.add(real)
                    found.append(folder)
                return
            if depth == 0:
                return
            children = sorted(folder.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            return
        for child in children:
            if child.name.startswith(".") or child.name in REPO_SCAN_SKIP:
                continue
            try:
                if child.is_dir() and not child.is_symlink():
                    visit(child, depth - 1)
            except OSError:
                continue

    for root in roots:
        if root.is_dir():
            visit(root, 2)
    repos = []
    for folder in found:
        rc, url, _ = run_cmd([git, "config", "--get", "remote.origin.url"], cwd=folder, timeout=10)
        repos.append({"path": str(folder), "name": folder.name,
                      "remote": url.strip() if rc == 0 and isinstance(url, str) else "",
                      "robot": _looks_like_robot_code(folder)})
    repos.sort(key=lambda r: (not r["robot"], r["name"].lower()))
    return repos[:30]


def default_repo_roots(home: Path, tool_root: Path) -> list[Path]:
    roots = [tool_root.parent, home]
    for sub in ("Documents", "Desktop", "robotics", "code", "src", "git", "GitHub", "Projects",
                "Documents/GitHub", "StudioProjects", "AndroidStudioProjects", "IdeaProjects"):
        roots.append(home / sub)
    out: list[Path] = []
    for r in roots:
        if r not in out:
            out.append(r)
    return out


class Setup:
    """Owns config.local.json: first-run setup from the extension, and pairing."""

    def __init__(self, path: Path, tool_root: Path = TOOL_ROOT, log=None, pairing: bool = False):
        self.path = path
        self.tool_root = tool_root
        self.pairing = pairing      # --pair: the next extension to set up gets pinned too
        self.problem: str | None = None
        self.lock = threading.Lock()
        self._log = log or (lambda msg: print(msg, file=sys.stderr, flush=True))

    def log(self, msg: str) -> None:
        self._log(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")

    def read_raw(self) -> dict:
        """What the config file holds now; {} when it is missing or unreadable."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def try_load(self) -> dict | None:
        """The built config, or None (and self.problem says why) to start in setup mode."""
        try:
            cfg = build_config(load_config_file(self.path), self.tool_root)
        except ConfigError as e:
            self.problem = str(e)
            return None
        self.problem = None
        return cfg

    def status_body(self) -> dict:
        return {"helper": "online", "version": VERSION, "hubReachable": False, "busy": False,
                "tokenConfigured": False, "lastOperation": None,
                "setupNeeded": True, "setupProblem": self.problem}

    # ---- GET /setup -----------------------------------------------------

    def info(self, helper: "Helper | None") -> dict:
        raw = self.read_raw()
        merged = dict(DEFAULTS)
        merged.update(raw)
        git = _find_program(str(merged.get("git_path") or "git"), GIT_SPOTS)
        adb = _find_program(str(merged.get("adb_path") or "adb"), ADB_SPOTS)
        git_name = ""
        if git:
            rc, out, _ = run_cmd([git, "config", "--global", "user.name"], timeout=10)
            git_name = out.strip() if rc == 0 and isinstance(out, str) else ""
        roots_raw = merged.get("repo_search_dirs")
        if isinstance(roots_raw, list) and roots_raw:
            roots = [Path(str(r)).expanduser() for r in roots_raw]
        else:
            roots = default_repo_roots(Path.home(), self.tool_root)
        current = str(helper.repo) if helper else str(raw.get("code_repo_path") or "")
        return {
            "configured": helper is not None,
            "codeRepoPath": current,
            "repos": find_repos(roots, self.tool_root, git) if git else [],
            "git": {"found": bool(git), "path": git or "", "userName": git_name},
            "adb": {"found": bool(adb), "path": adb or ""},
            "wifiNow": current_ssid(merged),
            "hubSsid": str(merged.get("hub_ssid") or ""),
            "internetSsid": str(merged.get("internet_ssid") or ""),
            "autoWifi": bool(merged.get("auto_wifi")),
            # Whether a password is saved for each name; the passwords never leave the helper.
            "wifiPasswordSaved": {
                field: bool(isinstance(pw, dict) and merged.get(key) and pw.get(merged.get(key)))
                for field, key, pw in (("hub", "hub_ssid", merged.get("wifi_passwords")),
                                       ("internet", "internet_ssid", merged.get("wifi_passwords")))},
            "autoPush": bool(merged.get("auto_push")),
            "cloneParent": str(self.tool_root.parent),
            "platform": sys.platform,
        }

    # ---- POST /setup ----------------------------------------------------

    def _clone(self, url: str, git: str) -> Path:
        m = GITHUB_URL_RE.match(url.strip())
        if not m:
            raise HelperError(400, "bad_request",
                              "Paste the repo's GitHub link, like https://github.com/team/robot-code")
        name = m.group(2)
        target = self.tool_root.parent / name
        if target.exists():
            if (target / ".git").exists():
                self.log(f"Robot repo already downloaded: {target}")
                return target
            raise HelperError(409, "bad_request", f"{target} already exists and isn't a Git repo. "
                              "Pick it as a folder instead, or move it out of the way.")
        self.log(f"Downloading {url} to {target}")
        rc, out, err = run_cmd([git, "clone", "-q", f"https://github.com/{m.group(1)}/{name}.git",
                                str(target)], timeout=600, env={"GIT_TERMINAL_PROMPT": "0"})
        if rc != 0:
            if target.exists():
                _rmtree(target)
            raise HelperError(502, "git_failed",
                              f"Couldn't download {url}: {_combined(out, err) or f'exit {rc}'}. "
                              "Check that you accepted the invite to that repo on GitHub and that "
                              "Git is signed in (run: gh auth login, then gh auth setup-git).")
        return target

    def apply(self, body: dict, origin: str | None, pin: bool) -> tuple[dict, str]:
        """Write the config from the onboarding answers. Returns (built config, token)."""
        raw = self.read_raw()
        merged = dict(DEFAULTS)
        merged.update(raw)
        git = _find_program(str(merged.get("git_path") or "git"), GIT_SPOTS)
        if not git:
            raise HelperError(400, "bad_config", "Git isn't installed on this laptop. Install it, "
                              "then try again (the setup script can do it for you).")
        if git != shutil.which(str(merged.get("git_path") or "git")):
            raw["git_path"] = git  # found outside PATH: remember where
        adb = _find_program(str(merged.get("adb_path") or "adb"), ADB_SPOTS)
        if adb and adb != shutil.which(str(merged.get("adb_path") or "adb")):
            raw["adb_path"] = adb

        clone_url = body.get("cloneUrl")
        repo_path = body.get("codeRepoPath")
        if isinstance(clone_url, str) and clone_url.strip():
            repo = self._clone(clone_url, git)
        elif isinstance(repo_path, str) and repo_path.strip():
            repo = Path(repo_path.strip()).expanduser()
        else:
            raise HelperError(400, "bad_request", "Pick the folder with your robot code.")
        raw["code_repo_path"] = repo.as_posix()

        for key, field in (("hub_ssid", "hubSsid"), ("internet_ssid", "internetSsid")):
            v = body.get(field)
            if v is not None:
                if not isinstance(v, str):
                    raise HelperError(400, "bad_request", f"{field} must be a string.")
                raw[key] = v.strip()
        passwords = raw.get("wifi_passwords")
        passwords = dict(passwords) if isinstance(passwords, dict) else {}
        for key, field in (("hub_ssid", "hubWifiPassword"), ("internet_ssid", "internetWifiPassword")):
            v = body.get(field)
            if v is None or v == "":
                continue  # blank keeps the saved one
            if not isinstance(v, str):
                raise HelperError(400, "bad_request", f"{field} must be a string.")
            ssid = raw.get(key)
            if not ssid:
                raise HelperError(400, "bad_request", "Type the Wi-Fi name before its password.")
            passwords[ssid] = v
        if passwords:
            raw["wifi_passwords"] = passwords
        for key, field in (("auto_wifi", "autoWifi"), ("auto_push", "autoPush")):
            v = body.get(field)
            if v is not None:
                if not isinstance(v, bool):
                    raise HelperError(400, "bad_request", f"{field} must be true or false.")
                raw[key] = v

        token = raw.get("helper_token")
        if not isinstance(token, str) or len(token) < TOKEN_MIN or token.startswith(TOKEN_PLACEHOLDER):
            raw["helper_token"] = token = secrets.token_hex(16)
        if pin and origin:
            origins = raw.get("allowed_origins")
            origins = [o for o in origins if isinstance(o, str)] if isinstance(origins, list) else []
            if origin.rstrip("/") not in [o.rstrip("/") for o in origins]:
                origins.append(origin.rstrip("/"))
            raw["allowed_origins"] = origins

        try:
            cfg = build_config(raw, self.tool_root)
        except ConfigError as e:
            raise HelperError(400, "bad_config", str(e))
        self.write(raw)
        self.problem = None
        self.pairing = False
        return cfg, token

    def write(self, raw: dict) -> None:
        if self.path.exists():
            try:
                json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                shutil.copy2(self.path, self.path.with_name(self.path.name + ".bak"))
        fd, tmp = tempfile.mkstemp(prefix=".config-", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(json.dumps(raw, indent=4) + "\n")
            if os.name != "nt":
                os.chmod(tmp, 0o600)  # it holds the token
            os.replace(tmp, self.path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise
        self.log(f"Saved settings to {self.path}")


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------

class HelperServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR lets a second helper bind the same port silently.
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, addr, handler, helper: Helper | None, setup: Setup | None = None):
        self.helper = helper    # None while in setup mode
        self.setup = setup
        super().__init__(addr, handler)

    def allowed_origins(self) -> list[str]:
        return self.helper.cfg["allowed_origins"] if self.helper else []

    @property
    def port(self) -> int:
        return self.server_address[1]


class Handler(BaseHTTPRequestHandler):
    server: HelperServer
    server_version = "FTCSyncHelper/" + VERSION
    sys_version = ""

    def log_message(self, fmt, *args):  # quiet: the helper logs operations itself
        pass

    # ---- responses ------------------------------------------------------

    def _send(self, status: int, payload: dict | None) -> None:
        body = b"" if payload is None else json.dumps(payload).encode("utf-8")
        self.send_response(status)
        if payload is not None:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)

    def _fail(self, status: int, code: str, message: str) -> None:
        self._send(status, error_body(message, code))

    # ---- gatekeeping ----------------------------------------------------

    def _gate(self) -> bool:
        """Host and Origin checks, run before routing. False means a 403 was sent."""
        port = self.server.port
        host = (self.headers.get("Host") or "").strip().lower()
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            self._fail(403, "bad_origin", "Requests must be addressed to 127.0.0.1 or localhost.")
            return False
        origin = self.headers.get("Origin")
        if origin is not None:
            scheme = urlparse(origin).scheme.lower()
            if scheme not in EXTENSION_SCHEMES:
                self._fail(403, "bad_origin", "Only the FTC sync extension may use the helper.")
                return False
            if not self._origin_allowed() and not self._may_pair():
                self._fail(403, "not_paired",
                           "This copy of the extension isn't paired with the helper. Restart the "
                           "helper with --pair (python3 scripts/local_helper.py --pair), then "
                           "open the extension again.")
                return False
        return True

    def _origin_allowed(self) -> bool:
        """No Origin (a local program, or Chrome's extension GETs, which send none) is allowed here."""
        allowed = self.server.allowed_origins()
        origin = self.headers.get("Origin")
        return origin is None or not allowed or origin.rstrip("/") in allowed

    def _may_pair(self) -> bool:
        """True while a new extension may set up and be pinned: first run, or --pair."""
        setup = self.server.setup
        return setup is not None and (self.server.helper is None or setup.pairing)

    def _authorized(self) -> bool:
        if self.server.helper is None:
            return False
        if not self._origin_allowed():
            return False
        given = self.headers.get("X-FTC-Token") or ""
        expected = self.server.helper.cfg["helper_token"]
        return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))

    def _read_json(self) -> dict:
        length = self.headers.get("Content-Length")
        try:
            n = int(length) if length is not None else 0
        except ValueError:
            raise HelperError(400, "bad_request", "Bad Content-Length.")
        if n < 0 or n > MAX_BODY:
            raise HelperError(400, "bad_request", "Request body is too large.")
        raw = self.rfile.read(n) if n else b""
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise HelperError(400, "bad_request", "Request body must be JSON.")
        if not isinstance(data, dict):
            raise HelperError(400, "bad_request", "Request body must be a JSON object.")
        return data

    def _dispatch(self, fn) -> None:
        try:
            status, body = 200, fn()
        except HelperError as e:
            status, body = e.status, e.body()
        except Exception as e:  # report real errors instead of a dropped connection
            self.server.helper.log(f"Unexpected error: {e!r}")
            status, body = 500, error_body(f"Unexpected error: {e}", "internal_error")
        try:
            self._send(status, body)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the popup closed before the answer came; nothing to tell it

    # ---- methods --------------------------------------------------------

    def do_OPTIONS(self):
        if not self._gate():  # non-extension origins already got 403
            return
        self._send(204, None)

    def do_GET(self):
        if not self._gate():
            return
        path = urlparse(self.path).path
        helper = self.server.helper
        setup = self.server.setup
        if path == "/status":
            if helper is None:
                return self._dispatch(setup.status_body)
            return self._dispatch(lambda: {**helper.status(), "setupNeeded": False,
                                           "pairing": bool(setup and setup.pairing)})
        if path == "/setup":
            if setup is None:
                return self._fail(404, "not_found", "Setup isn't available.")
            if not (self._may_pair() or self._authorized()):
                return self._fail(401, "unauthorized", "Missing or wrong X-FTC-Token.")
            return self._dispatch(lambda: setup.info(helper))
        if helper is None:
            return self._fail(503, "setup_needed", "The helper isn't set up yet. Open the extension to set it up.")
        query = parse_qs(urlparse(self.path).query)
        robot = query.get("robot", [None])[0]
        if path == "/commits":
            return self._dispatch(lambda: helper.commits(robot))
        m = re.fullmatch(r"/commits/([^/]+)/files", path)
        if m:
            return self._dispatch(lambda: helper.commit_files(unquote(m.group(1)), robot))
        self._fail(404, "not_found", f"No endpoint GET {path}")

    def do_POST(self):
        if not self._gate():
            return
        path = urlparse(self.path).path
        helper = self.server.helper
        if path == "/setup":
            if self.server.setup is None:
                return self._fail(404, "not_found", "Setup isn't available.")
            if not (self._may_pair() or self._authorized()):
                return self._fail(401, "unauthorized", "Missing or wrong X-FTC-Token.")
            return self._dispatch(lambda: self._setup(self._read_json()))
        if path == "/pair":  # POST, because Chrome sends the Origin header only then
            return self._dispatch(self._pair)
        if helper is None:
            return self._fail(503, "setup_needed", "The helper isn't set up yet. Open the extension to set it up.")
        routes = {"/sync": helper.sync, "/restore": helper.restore, "/hub-status": helper.hub_status,
                  "/pull": helper.pull, "/robots/assign": helper.assign_hub, "/robots/rename": helper.rename_robot}
        if path not in routes:
            self._fail(404, "not_found", f"No endpoint POST {path}")
            return
        if not self._authorized():
            self._fail(401, "unauthorized", "Missing or wrong X-FTC-Token. Check the helper token in the extension settings.")
            return
        self._dispatch(lambda: routes[path](self._read_json()))

    def _pair(self) -> dict:
        """Give the token back to the extension it was made for (reinstall, cleared storage)."""
        helper = self.server.helper
        origin = (self.headers.get("Origin") or "").rstrip("/")
        if helper is None or not origin or origin not in self.server.allowed_origins():
            setup = self.server.setup
            raise HelperError(403, "not_paired", "This extension isn't paired with the helper.",
                              pairing=bool(setup and setup.pairing))
        return {"token": helper.cfg["helper_token"]}

    def _setup(self, body: dict) -> dict:
        server = self.server
        setup = server.setup
        with setup.lock:
            old = server.helper
            if old is not None and not old.lock.acquire(blocking=False):
                raise HelperError(409, "busy", "The helper is busy. Try again when it finishes.")
            try:
                origin = self.headers.get("Origin")
                pin = self._may_pair() and origin is not None
                cfg, token = setup.apply(body, origin, pin)
                if old is not None and cfg["helper_port"] != old.cfg["helper_port"]:
                    cfg["helper_port"] = old.cfg["helper_port"]  # takes effect on restart
                new = Helper(cfg, log=old._log if old else setup._log)
                if old is not None:
                    new.editor.refreshed = old.editor.refreshed
                if old is not None:
                    new._last_op = old._last_op
                server.helper = new
            finally:
                if old is not None:
                    old.lock.release()
        new.log(f"Set up. Robot repo: {new.repo}")
        return {"success": True, "token": token, "codeRepoPath": str(new.repo)}

    def _not_allowed(self):
        if self._gate():
            self._fail(405, "bad_request", f"Method {self.command} is not allowed.")

    do_PUT = do_DELETE = do_PATCH = _not_allowed


def make_server(helper: Helper | None, port: int | None = None,
                setup: Setup | None = None) -> HelperServer:
    if port is None:
        port = helper.cfg["helper_port"] if helper else DEFAULTS["helper_port"]
    return HelperServer(("127.0.0.1", port), Handler, helper, setup)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Salsanator: FTC Control Hub sync helper")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH,
                        help="config file (default: config.local.json in the tool folder)")
    parser.add_argument("--pair", action="store_true",
                        help="let a new copy of the extension pair with this helper")
    args = parser.parse_args(argv)
    if sys.version_info < (3, 10):
        print("[ERROR] Python 3.10 or newer is required.", file=sys.stderr)
        return 2
    setup = Setup(args.config.resolve(), pairing=args.pair)
    cfg = setup.try_load()
    helper = Helper(cfg) if cfg else None
    raw_port = setup.read_raw().get("helper_port", DEFAULTS["helper_port"])
    port = cfg["helper_port"] if cfg else (raw_port if isinstance(raw_port, int) else DEFAULTS["helper_port"])
    try:
        server = make_server(helper, port, setup)
    except OSError as e:
        print(f"[ERROR] Cannot listen on 127.0.0.1:{port}: {e}. "
              "Is the helper already running?", file=sys.stderr)
        return 2
    setup.log(f"Salsanator helper {VERSION} listening on http://127.0.0.1:{server.port}")
    setup.log("I'll be back(ed up). Leave this window open while you work.")
    if helper:
        setup.log(f"Robot repo: {helper.repo}")
        setup.log(f"Backups: {helper.backups} (keeping newest {cfg['backup_keep']})")
        if args.pair:
            setup.log("Pairing is on: open the extension in the browser you want to pair.")
    else:
        setup.log(f"Not set up yet: {setup.problem}")
        setup.log("Click the Salsanator button in your browser to finish setup there.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        setup.log("Stopping.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
