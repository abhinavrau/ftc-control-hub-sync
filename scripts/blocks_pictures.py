"""Pictures of Blocks programs, and the BLOCKS.md page that shows them on GitHub.

Used by local_helper.py during a backup:

1. EditorFiles copies the Blocks editor's own JavaScript and CSS from the
   Control Hub (the same files FtcBlocks.html loads, plus /hardware, the
   Hub's list of configured devices) into a cache folder on the laptop.
2. Drawer opens a page the helper serves (blocks_draw.js) in a hidden
   browser that is already on the laptop (Chrome, Edge, Chromium, Brave or
   Firefox). That page draws each program with those editor files and posts
   the picture back (SVG by default, or WebP or PNG). No Hub is needed for this part.
3. blocks_index() writes BLOCKS.md from the .blk files: each program's type,
   devices, functions, the notes written in its blocks, and its picture.

Python standard library only, like the helper.
"""
from __future__ import annotations

import html
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urlparse
from urllib.request import Request, urlopen

PICTURES_DIR = "blocks-pictures"
CONFIG_DIR = "robot-config"
ACTIVE_CONFIG_FILE = "active-config.txt"
CONTAINER_TAGS = {"Robot", "LynxUsbDevice", "LynxModule"}
INDEX_FILE = "BLOCKS.md"
DRAW_SCRIPT = Path(__file__).resolve().parent / "blocks_draw.js"

# FtcBlocks.html files the drawing page doesn't need: they talk to the Hub.
SKIP_EDITOR_FILES = ("js/less.min.js", "js/websocket-iframe.js")
EDITOR_FILE_RE = re.compile(r"""["']([A-Za-z0-9_./\-]+\.(?:js|css))["']""")
SAFE_PATH_RE = re.compile(r"^[A-Za-z0-9_\-][A-Za-z0-9_./\-]*$")
JOB_RE = re.compile(r"^[A-Za-z0-9_\-]{20,64}$")
DEVICE_RE = re.compile(r"^(.+?)As([A-Z][A-Za-z0-9]*)$")
MAX_PICTURE = 40 * 1024 * 1024

# picture_format -> file extension. SVG is text, so git stores it small and keeps
# only the changes when a program is edited; WebP and PNG are whole images each time.
PICTURE_FORMATS = {"svg": "svg", "webp": "webp", "png": "png"}
PICTURE_EXTS = tuple(PICTURE_FORMATS.values())


def picture_ok(fmt: str, body: bytes) -> bool:
    """Whether body looks like a picture in this format (what the drawing page sends)."""
    if fmt == "png":
        return body.startswith(b"\x89PNG\r\n\x1a\n")
    if fmt == "webp":
        return body[:4] == b"RIFF" and body[8:12] == b"WEBP"
    if fmt == "svg":
        try:
            return body.decode("utf-8").startswith("<svg")
        except UnicodeDecodeError:
            return False
    return False

FLAVORS = {"TELEOP": "TeleOp", "AUTONOMOUS": "Autonomous", "UTILITY": "Utility", "NONE": "Not an OpMode"}


# --------------------------------------------------------------------------
# The editor's files, copied from the Hub
# --------------------------------------------------------------------------

def editor_file_list(page: str) -> tuple[list[str], list[str]]:
    """The scripts and style sheets FtcBlocks.html loads, in page order, as Hub paths without a leading /."""
    scripts: list[str] = []
    styles: list[str] = []
    for m in EDITOR_FILE_RE.finditer(page):
        path = m.group(1).lstrip("/")
        if path.startswith("./"):
            path = path[2:]
        if not SAFE_PATH_RE.match(path) or ".." in path.split("/") or path in SKIP_EDITOR_FILES:
            continue
        target = scripts if path.endswith(".js") else styles
        if path not in target:
            target.append(path)
    return scripts, styles


class EditorFiles:
    """The Hub's Blocks editor files, cached on the laptop so pictures work away from the Hub."""

    def __init__(self, cache_dir: Path, log=None):
        self.dir = cache_dir
        self._log = log or (lambda m: None)
        self.lock = threading.Lock()
        self.refreshed = False  # the full copy is refreshed once per helper run

    @property
    def manifest_path(self) -> Path:
        return self.dir / "manifest.json"

    def manifest(self) -> dict | None:
        try:
            m = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(m, dict) or not isinstance(m.get("scripts"), list):
            return None
        return m

    def ready(self) -> bool:
        return self.manifest() is not None

    def fetch(self, host: str, port: int, timeout: float = 10.0) -> None:
        """Copy the editor files from the Hub. Keeps the old copy if anything fails.

        The full copy happens once per helper run; later backups only refresh
        /hardware, which changes when the team changes the robot configuration.
        """
        base = f"http://{host}:{port}/"

        def get(path: str) -> bytes:
            with urlopen(Request(base + path, headers={"User-Agent": "Salsanator"}), timeout=timeout) as r:
                return r.read()

        with self.lock:
            hardware = get("hardware")
            if self.refreshed and self.ready():
                _atomic_write(self.dir / "hub" / "hardware.js", hardware)
                return
            page = get("FtcBlocks.html").decode("utf-8", "replace")
            scripts, styles = editor_file_list(page)
            if not any(s.endswith("blockly_compressed.js") for s in scripts):
                raise OSError("FtcBlocks.html on the Hub doesn't list the Blockly files")
            fresh = Path(tempfile.mkdtemp(prefix="editor-", dir=self._parent()))
            try:
                got_scripts, got_styles = [], []
                for path in scripts + styles:
                    try:
                        data = get(path)
                    except HTTPError as e:  # the Hub doesn't have it; anything else keeps the old copy
                        self._log(f"Pictures: skipped editor file {path}: {e}")
                        continue
                    dest = fresh / "hub" / path
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(data)
                    (got_scripts if path.endswith(".js") else got_styles).append(path)
                (fresh / "hub" / "hardware.js").write_bytes(hardware)
                (fresh / "manifest.json").write_text(json.dumps(
                    {"scripts": got_scripts, "styles": got_styles,
                     "fetchedAt": time.strftime("%Y-%m-%dT%H:%M:%S")}, indent=1), encoding="utf-8")
                old = self.dir.with_name(self.dir.name + ".old")
                shutil.rmtree(old, ignore_errors=True)
                if self.dir.exists():
                    os.replace(self.dir, old)
                os.replace(fresh, self.dir)
                shutil.rmtree(old, ignore_errors=True)
            finally:
                shutil.rmtree(fresh, ignore_errors=True)
            self.refreshed = True
            self._log(f"Pictures: copied {len(got_scripts) + len(got_styles)} Blocks editor files from the Hub")

    def _parent(self) -> Path:
        self.dir.parent.mkdir(parents=True, exist_ok=True)
        return self.dir.parent

    def file(self, rel: str) -> Path | None:
        """A cached editor file, or None. rel is a path under hub/."""
        if not SAFE_PATH_RE.match(rel) or ".." in rel.split("/"):
            return None
        p = self.dir / "hub" / rel
        return p if p.is_file() else None

    def page(self) -> str:
        """The drawing page: the editor's styles and scripts, the Hub's devices, then blocks_draw.js."""
        m = self.manifest() or {"scripts": [], "styles": []}
        esc = lambda s: s.replace("&", "&amp;").replace('"', "&quot;")  # noqa: E731
        styles = "".join(f'<link rel="stylesheet" href="hub/{esc(s)}">\n' for s in m.get("styles", []))
        scripts = "".join(f'<script src="hub/{esc(s)}"></script>\n' for s in m["scripts"])
        return ("<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\"><title>Salsanator drawing</title>\n"
                + styles + scripts
                # The editor adds /hardware after its own files (initializeFtcBlocks).
                + '<script src="hub/hardware.js"></script>\n'
                + '<script src="draw.js"></script>\n'
                + '</head><body><div id="area" style="width:1600px;height:1200px"></div></body></html>\n')


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


# --------------------------------------------------------------------------
# Finding a browser to draw with
# --------------------------------------------------------------------------

CHROMIUM_NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                  "microsoft-edge", "microsoft-edge-stable", "brave-browser")


def find_browser(configured: str = "", plat: str = sys.platform, env: dict | None = None,
                 exists=os.path.isfile, which=shutil.which) -> tuple[str, str] | None:
    """(kind, path) of a browser that can draw headless: kind is "chromium" or "firefox"."""
    env = os.environ if env is None else env
    if configured:
        path = configured if exists(configured) else which(configured)
        if not path:
            return None
        return ("firefox" if "firefox" in Path(path).name.lower() else "chromium", path)
    spots: list[tuple[str, str]] = []
    if plat == "win32":
        roots = [env.get(k, "") for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        for root in filter(None, roots):
            spots += [("chromium", rf"{root}\Google\Chrome\Application\chrome.exe"),
                      ("chromium", rf"{root}\Microsoft\Edge\Application\msedge.exe"),
                      ("chromium", rf"{root}\BraveSoftware\Brave-Browser\Application\brave.exe")]
        for root in filter(None, roots):
            spots.append(("firefox", rf"{root}\Mozilla Firefox\firefox.exe"))
    elif plat == "darwin":
        home = env.get("HOME", "")
        for apps in ("/Applications", f"{home}/Applications" if home else ""):
            if not apps:
                continue
            spots += [("chromium", f"{apps}/Google Chrome.app/Contents/MacOS/Google Chrome"),
                      ("chromium", f"{apps}/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
                      ("chromium", f"{apps}/Chromium.app/Contents/MacOS/Chromium"),
                      ("chromium", f"{apps}/Brave Browser.app/Contents/MacOS/Brave Browser"),
                      ("firefox", f"{apps}/Firefox.app/Contents/MacOS/firefox")]
    else:
        for name in CHROMIUM_NAMES:
            found = which(name)
            if found:
                return ("chromium", found)
        found = which("firefox")
        return ("firefox", found) if found else None
    for kind, path in spots:
        if exists(path):
            return (kind, path)
    return None


def browser_command(kind: str, path: str, url: str, profile: Path) -> list[str]:
    if kind == "firefox":
        return [path, "--headless", "--no-remote", "--profile", str(profile), url]
    cmd = [path, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
           "--disable-extensions", "--disable-background-networking", "--disable-sync",
           "--mute-audio", f"--user-data-dir={profile}", "--window-size=1600,1200"]
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        cmd.append("--no-sandbox")  # Chrome refuses to start as root otherwise (CI containers)
    return cmd + [url]


# --------------------------------------------------------------------------
# Drawing
# --------------------------------------------------------------------------

@dataclass
class DrawJob:
    blocks_dir: Path
    names: list[str]
    format: str = "svg"
    pictures: dict[str, bytes] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)
    error: str | None = None
    done: threading.Event = field(default_factory=threading.Event)


class Drawer:
    """Runs drawing jobs and answers the drawing page's requests (see handle_get/handle_post)."""

    def __init__(self, editor: EditorFiles, log=None):
        self.editor = editor
        self._log = log or (lambda m: None)
        self.jobs: dict[str, DrawJob] = {}
        self._lock = threading.Lock()
        self._server: DrawServer | None = None

    def start(self) -> int:
        """Start the drawing page's own little server on a free port, and return the port.

        It is separate from the helper's server on purpose: a different port is a
        different origin, so the editor's JavaScript (copied from the Hub) can't
        read the helper's API from the drawing page.
        """
        if self._server is None:
            self._server = DrawServer(self)
            threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self._server.port

    def stop(self) -> None:
        server, self._server = self._server, None
        if server is not None:
            server.shutdown()
            server.server_close()

    def draw(self, blocks_dir: Path, names: list[str], browser: tuple[str, str],
             profile_parent: Path, timeout: float, fmt: str = "svg") -> DrawJob:
        job = DrawJob(blocks_dir=blocks_dir, names=list(names), format=fmt)
        job_id = secrets.token_urlsafe(24)
        with self._lock:
            self.jobs[job_id] = job
        profile_parent.mkdir(parents=True, exist_ok=True)
        for old in profile_parent.glob("browser-*"):  # left by a helper that was closed mid-drawing
            shutil.rmtree(old, ignore_errors=True)
        profile = Path(tempfile.mkdtemp(prefix="browser-", dir=profile_parent))
        kind, path = browser
        proc = None
        try:
            url = f"http://127.0.0.1:{self.start()}/draw/{job_id}/"
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.Popen(browser_command(kind, path, url, profile),
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, creationflags=flags)
            deadline = time.monotonic() + timeout
            while not job.done.wait(0.2):
                if proc.poll() is not None:
                    job.error = f"the browser closed early (exit {proc.returncode})"
                    break
                if time.monotonic() > deadline:
                    job.error = f"the browser didn't finish in {int(timeout)} seconds"
                    break
        except OSError as e:
            job.error = f"could not start {path}: {e}"
        finally:
            with self._lock:
                self.jobs.pop(job_id, None)
            self.stop()
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(5)
            for _ in range(20):  # Windows holds profile files for a moment after exit
                shutil.rmtree(profile, ignore_errors=True)
                if not profile.exists():
                    break
                time.sleep(0.25)
        return job

    def _job(self, job_id: str) -> DrawJob | None:
        if not JOB_RE.match(job_id):
            return None
        with self._lock:
            return self.jobs.get(job_id)

    def handle_get(self, job_id: str, rest: str) -> tuple[int, str, bytes]:
        """(status, content type, body) for GET /draw/<job>/<rest>."""
        job = self._job(job_id)
        if job is None:
            return 404, "text/plain", b"no such drawing job"
        if rest == "":
            return 200, "text/html; charset=utf-8", self.editor.page().encode("utf-8")
        if rest == "draw.js":
            return 200, "text/javascript; charset=utf-8", DRAW_SCRIPT.read_bytes()
        if rest == "list.json":
            return 200, "application/json", json.dumps({"names": job.names, "format": job.format}).encode("utf-8")
        if rest.startswith("blk/"):
            name = rest[4:]
            if name not in job.names:
                return 404, "text/plain", b"not in this job"
            return 200, "text/plain; charset=utf-8", (job.blocks_dir / f"{name}.blk").read_bytes()
        if rest.startswith("hub/"):
            p = self.editor.file(rest[4:])
            if p is None:
                return 404, "text/plain", b"not found"
            ctype = {".css": "text/css; charset=utf-8",
                     ".js": "text/javascript; charset=utf-8"}.get(p.suffix, "application/octet-stream")
            return 200, ctype, p.read_bytes()
        return 404, "text/plain", b"not found"

    def handle_post(self, job_id: str, rest: str, body: bytes) -> int:
        job = self._job(job_id)
        if job is None:
            return 404
        if rest.startswith("picture/"):
            name = rest[len("picture/"):]
            if name not in job.names or not picture_ok(job.format, body):
                return 400
            job.pictures[name] = body
            return 204
        if rest.startswith("error/"):
            name = rest[6:]
            if name not in job.names:
                return 400
            job.errors[name] = body.decode("utf-8", "replace")[:300]
            return 204
        if rest == "done":
            try:
                info = json.loads(body or b"{}")
            except ValueError:
                info = {}
            if isinstance(info, dict) and info.get("error"):
                job.error = str(info["error"])[:300]
            job.done.set()
            return 204
        return 404


class DrawServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, drawer: Drawer):
        self.drawer = drawer
        super().__init__(("127.0.0.1", 0), DrawHandler)
        self.port = self.server_address[1]


class DrawHandler(BaseHTTPRequestHandler):
    """Serves /draw/<job>/... to the hidden browser, and nothing else."""

    server: DrawServer

    def log_message(self, fmt, *args):  # quiet
        pass

    def _route(self) -> tuple[str, str] | None:
        own = f"127.0.0.1:{self.server.port}"
        origin = self.headers.get("Origin")
        if (self.headers.get("Host") or "").strip().lower() != own or (
                origin is not None and origin.rstrip("/") != f"http://{own}"):
            self._reply(403, "text/plain", b"not allowed")
            return None
        m = re.fullmatch(r"/draw/([^/]+)/(.*)", urlparse(self.path).path)
        if not m:
            self._reply(404, "text/plain", b"not found")
            return None
        return m.group(1), unquote(m.group(2))

    def _reply(self, status: int, ctype: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        route = self._route()
        if route:
            self._reply(*self.server.drawer.handle_get(*route))

    def do_POST(self):
        route = self._route()
        if not route:
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n < 0 or n > MAX_PICTURE:
            return self._reply(400, "text/plain", b"bad Content-Length")
        self._reply(self.server.drawer.handle_post(*route, self.rfile.read(n) if n else b""), "text/plain", b"")


# --------------------------------------------------------------------------
# BLOCKS.md
# --------------------------------------------------------------------------

@dataclass
class ProgramInfo:
    name: str
    flavor: str = ""
    group: str = ""
    description: str = ""
    enabled: bool = True
    devices: list[tuple[str, str]] = field(default_factory=list)
    functions: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    readable: bool = True


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def read_program(name: str, blk: str) -> ProgramInfo:
    info = ProgramInfo(name=name)
    if "<!DOCTYPE" in blk or "<!ENTITY" in blk:
        info.readable = False
        return info
    end = blk.find("</xml>")
    blocks_xml = blk[: end + 6] if end != -1 else blk
    extra = blk[end + 6:] if end != -1 else ""
    m = re.search(r"<OpModeMeta\b([^>]*)/?>", extra)
    if m:
        attrs = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
        info.flavor = attrs.get("flavor", "")
        info.group = attrs.get("group", "")
        info.description = attrs.get("description", "")
    m = re.search(r'<Enabled\s+value="(\w+)"', extra)
    if m:
        info.enabled = m.group(1).lower() != "false"
    try:
        root = ET.fromstring(blocks_xml)
    except ET.ParseError:
        info.readable = False
        return info
    seen_devices: set[str] = set()
    for el in root.iter():
        tag = _local(el.tag)
        if tag in ("block", "shadow"):  # shadows hold device names too (the webcam block)
            btype = el.get("type", "")
            fields = {f.get("name"): (f.text or "") for f in el if _local(f.tag) == "field"}
            if btype == "comment" and fields.get("COMMENT", "").strip():
                info.notes.append(fields["COMMENT"].strip())
            if btype.startswith("procedures_def") and fields.get("NAME"):
                if fields["NAME"] not in info.functions:
                    info.functions.append(fields["NAME"])
            for fname, value in fields.items():
                if fname and re.fullmatch(r"IDENTIFIER\d*", fname):
                    dm = DEVICE_RE.match(value)
                    device = (dm.group(1), dm.group(2)) if dm else None
                elif fname == "WEBCAM_NAME" and value:  # webcams are picked by their configured name
                    device = (value, "WebcamName")
                else:
                    device = None
                if device and device[0] not in seen_devices:
                    seen_devices.add(device[0])
                    info.devices.append(device)
        elif tag == "comment" and (el.text or "").strip():
            info.notes.append((el.text or "").strip())
    info.devices.sort(key=lambda d: d[0].lower())
    return info


@dataclass
class RobotConfig:
    name: str
    devices: list[tuple[str, str, str, str]] = field(default_factory=list)  # name, type, hub, port


def is_robot_config(data: bytes) -> bool:
    """Whether an .xml file from /sdcard/FIRST is a robot configuration (root <Robot>)."""
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        return False
    try:
        return _local(ET.fromstring(data).tag) == "Robot"
    except Exception:  # ParseError, or LookupError for an unknown encoding
        return False


def read_robot_config(path: Path) -> RobotConfig | None:
    data = path.read_bytes()
    if not is_robot_config(data):
        return None
    cfg = RobotConfig(name=path.stem)

    def walk(el, hub: str) -> None:
        for child in el:
            tag = _local(child.tag)
            name = child.get("name")
            if tag == "LynxModule" and name:
                walk(child, name)
                continue
            if tag in CONTAINER_TAGS:
                walk(child, hub)
                continue
            if name:
                port = child.get("port", "")
                if child.get("bus") not in (None, ""):
                    port = f"I2C bus {child.get('bus')}"
                cfg.devices.append((name, tag, hub, port))
            walk(child, hub)

    walk(ET.fromstring(data), "")
    return cfg


def robot_configs(repo: Path) -> tuple[list[RobotConfig], str | None]:
    """The backed-up robot configurations and the name of the active one (if known)."""
    folder = repo / CONFIG_DIR
    configs = []
    if folder.is_dir():
        for p in sorted(folder.glob("*.xml"), key=lambda p: p.stem.lower()):
            c = read_robot_config(p)
            if c is not None:
                configs.append(c)
    active = None
    try:
        active = (folder / ACTIVE_CONFIG_FILE).read_text(encoding="utf-8").strip() or None
    except OSError:
        pass
    return configs, active


def identifier(name: str) -> str:
    """The name Blocks gives a configured device: its name without spaces and other symbols."""
    return re.sub(r"[^A-Za-z0-9_$]", "", name)


def _md(text: str) -> str:
    """Text that shows as itself in Markdown (no links, emphasis or HTML)."""
    text = " ".join(text.split())
    return re.sub(r"([\\`*_\[\]<>|~])", r"\\\1", text)


def _code(text: str, table: bool = False) -> str:
    text = text.replace("`", "'")
    return "`" + (text.replace("|", "\\|") if table else text) + "`"  # GitHub splits cells on | even in code


def _anchors(names: list[str]) -> dict[str, str]:
    """The link GitHub gives each program's heading: like its own, with -1, -2... for repeats."""
    used = {"blocks-programs": 1}  # the page title comes first
    out = {}
    for name in names:
        slug = re.sub(r"[^\w\- ]", "", " ".join(name.split()).lower()).replace(" ", "-")
        n = used.get(slug, 0)
        used[slug] = n + 1
        out[name] = f"{slug}-{n}" if n else slug
    return out


def picture_of(repo: Path, name: str) -> Path | None:
    """The program's picture in blocks-pictures/, in whichever format it was saved."""
    for ext in PICTURE_EXTS:
        p = repo / PICTURES_DIR / f"{name}.{ext}"
        if p.is_file():
            return p
    return None


def blocks_index(repo: Path) -> str | None:
    """BLOCKS.md for the robot repo, or None when it has no Blocks programs."""
    blocks = repo / "blocks"
    files = sorted(blocks.glob("*.blk"), key=lambda p: p.stem.lower()) if blocks.is_dir() else []
    if not files:
        return None
    programs = [read_program(p.stem, p.read_text(encoding="utf-8", errors="replace")) for p in files]
    configs, active_name = robot_configs(repo)
    active = next((c for c in configs if c.name == active_name), None)
    # Blocks names a device by its configured name without spaces and other symbols, and
    # the hubs themselves are devices too (ControlHubAsVoltageSensor).
    configured = ({identifier(d[0]) for d in active.devices} | {identifier(d[2]) for d in active.devices if d[2]}
                  if active else None)
    out = ["# Blocks programs", "",
           "Pictures and notes for every Blocks program on the robot, so anyone can read the code "
           "without a Control Hub. Salsanator remakes this page at each backup, so edit your "
           "programs in the Blocks editor, not here.", "",
           "| Program | Type | Group | On the Driver Station? |", "|---|---|---|---|"]
    anchors = _anchors([info.name for info in programs])
    for info in programs:
        out.append(f"| [{_md(info.name)}](#{anchors[info.name]}) | {FLAVORS.get(info.flavor, _md(info.flavor) or '-')} "
                   f"| {_md(info.group) or '-'} | {'Yes' if info.enabled else 'No (disabled)'} |")
    out.append("")
    for info in programs:
        out += [f"## {_md(info.name)}", ""]
        if not info.readable:
            out += ["_Salsanator couldn't read this program's file._", ""]
        if info.description:
            out += [_md(info.description), ""]
        if info.devices:
            out.append("**Devices:** " + ", ".join(
                f"{_code(n)} ({_md(t)})" + (" ⚠️ not in the active configuration"
                                           if configured is not None and identifier(n) not in configured
                                           else "")
                for n, t in info.devices))
            out.append("")
        if info.functions:
            out.append("**Functions:** " + ", ".join(_code(f) for f in info.functions))
            out.append("")
        if info.notes:
            out.append("**Notes in the blocks:**")
            out.append("")
            out += [f"- {_md(n)}" for n in info.notes]
            out.append("")
        pic = picture_of(repo, info.name)
        if pic is not None:
            out += [f"![Blocks for {_md(info.name)}]({PICTURES_DIR}/{quote(pic.name)})", ""]
        else:
            out += ["_No picture yet. It is drawn at the next backup on a laptop with Chrome, "
                    "Edge or Firefox installed._", ""]
    if configs:
        out += ["## Robot configuration", ""]
        if active:
            out += [f"The Hub's active configuration is **{_md(active.name)}**. Device names in the "
                    "programs above must match these names.", ""]
        for c in sorted(configs, key=lambda c: (c is not active, c.name.lower())):
            if c is not active:
                out += [f"<details><summary>{html.escape(c.name)} (not active)</summary>", ""]
            else:
                out += [f"### {_md(c.name)}", ""]
            out += ["| Device | Type | Hub | Port |", "|---|---|---|---|"]
            out += [f"| {_code(n, table=True)} | {_md(t)} | {_md(h) or '-'} | {_md(p) or '-'} |" for n, t, h, p in c.devices]
            out.append("")
            if c is not active:
                out += ["</details>", ""]
    return "\n".join(out).rstrip() + "\n"
