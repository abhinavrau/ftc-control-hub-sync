#!/usr/bin/env python3
"""Records the setup video (macOS), on a real Control Hub.

What it shows, with a title band and commentary above the picture:

  1. Get this tool: mkdir robotics, git clone this tool
  2. Run the setup: bash setup.sh checks the tools, signs in to GitHub, picks and clones
     the team's robot code repo, writes the settings and starts the helper
  3. Add the browser extension (chrome://extensions, Developer mode, Load unpacked), click
     its button on the Hub's page, and answer the Set up Salsanator page

The terminal is a real zsh in a stand-in home folder, so nothing from this Mac's own
account shows: it is drawn in the browser by xterm.js and recorded like the rest. Run on a
Mac on the Hub's Wi-Fi, with internet (a cable is fine) for the clone, nothing covering
the browser window, and no helper of your own running (about 3 minutes):

    python3 scripts/setup_video.py --robot-repo ~/code/zz-throwaway-robot

Stand-ins, so the video never shows or changes this Mac's own account:
  * The repo list setup.py shows is a made-up team's (YOUR-TEAM/...), and cloning
    YOUR-TEAM/team-12345-robot-code clones --robot-repo instead (url.insteadOf). The
    clone of this tool reads this checkout's committed files the same way.
  * GitHub shows a made-up student, Maya Lee (maya-lee-ftc). gh auth login is real up to
    GitHub's one-time code; the browser half can't be recorded, so the subtitle explains
    it and the gh stand-in then counts as signed in. No real GitHub account is used.
  * "Start the helper at login" runs the launch agent's program as a background process
    instead of adding it to this Mac's login items (a launchctl stand-in).
  * The setup page fills in the robot Wi-Fi it sees (HUB_SSID); INTERNET_SSID is typed, and
    Switch Wi-Fi stays on. Nothing switches during this video; the tutorial shows that.
--code-from copies this folder's current files over the fresh clone of this tool (for
recording before a branch is merged); the video still shows the clone.

macOS's folder picker cannot be driven from the browser, so when Load unpacked is clicked
the script loads the extension through Chrome's DevTools protocol instead, and the
subtitle says which folder to pick.

Output, in hub-backups/setup-<time>/ (ignored by Git): setup.mp4, captions.ass and the
raw screen.mp4. The stand-in home folder is deleted at the end.
"""
from __future__ import annotations

import argparse
import atexit
import fcntl
import json
import os
import pty
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import termios
import threading
import time
import traceback
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import local_helper as lh  # noqa: E402
import video_kit as vk  # noqa: E402

TOOL_ROOT = HERE.parent
HUB = "http://192.168.43.1:8080"
BLOCKS_LIST = f"{HUB}/?page=FtcBlocksProjects.html&pop=true"
CLONE_URL = "https://github.com/abhinavrau/ftc-control-hub-sync.git"
TEAM = "YOUR-TEAM"
HUB_SSID = "17346-CH-G"      # the Wi-Fi this laptop is on; the setup page fills it in
INTERNET_SSID = "Blownie Extra"
ROBOT_URL = f"https://github.com/{TEAM}/team-12345-robot-code.git"
DEMO_HOME = Path("/Users/Shared/ftc-setup-demo")
TERM_PORT = 47830
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07|\x1b[()][A-Z0-9]|\x1b[=>]")
PROMPT_RE = re.compile(r"team-laptop [^\n]*% *$")
XTERM = {
    "xterm.js": "https://cdn.jsdelivr.net/npm/@xterm/xterm@5.5.0/lib/xterm.js",
    "xterm.css": "https://cdn.jsdelivr.net/npm/@xterm/xterm@5.5.0/css/xterm.css",
    "addon-fit.js": "https://cdn.jsdelivr.net/npm/@xterm/addon-fit@0.10.0/lib/addon-fit.js",
}

TERMINAL_PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Terminal</title>
<link rel="stylesheet" href="/xterm.css">
<style>
  html, body { margin: 0; height: 100%; background: #2b2f36; }
  .win { position: absolute; inset: 18px 22px 22px; background: #1e1f22; border-radius: 10px;
         box-shadow: 0 12px 40px rgba(0,0,0,.45); overflow: hidden; display: flex; flex-direction: column; }
  .bar { height: 30px; background: #3a3d42; display: flex; align-items: center; padding: 0 12px;
         font: 600 13px -apple-system, sans-serif; color: #c9ccd1; }
  .dots span { display: inline-block; width: 12px; height: 12px; border-radius: 50%; margin-right: 7px; }
  .title { flex: 1; text-align: center; margin-right: 60px; }
  #term { flex: 1; padding: 10px 6px 6px 14px; }
</style></head>
<body><div class="win">
  <div class="bar"><span class="dots"><span style="background:#ff5f57"></span><span style="background:#febc2e"></span><span style="background:#28c840"></span></span><span class="title">Terminal</span></div>
  <div id="term"></div></div>
<script src="/xterm.js"></script><script src="/addon-fit.js"></script>
<script>
  const term = new Terminal({fontFamily: 'Menlo, monospace', fontSize: 17, lineHeight: 1.15,
    cursorBlink: true, theme: {background: '#1e1f22', foreground: '#e6e6e6'}});
  const fit = new FitAddon.FitAddon();
  term.loadAddon(fit);
  // gh asks for the background colour (OSC 11); the Python side answers it, once.
  term.parser.registerOscHandler(11, () => true);
  term.open(document.getElementById('term'));
  function refit() {
    fit.fit();
    fetch('/resize', {method: 'POST', body: JSON.stringify({cols: term.cols, rows: term.rows})});
  }
  refit();
  window.addEventListener('resize', refit);
  term.onData(d => fetch('/in', {method: 'POST', body: d}));
  let from = 0;
  async function poll() {
    try {
      const r = await fetch('/out?from=' + from);
      const buf = new Uint8Array(await r.arrayBuffer());
      if (buf.length) { term.write(buf); from += buf.length; }
    } catch (e) {}
    setTimeout(poll, 40);
  }
  poll();
  term.focus();
  window.ready = true;
</script></body></html>"""


class Shell:
    """A real zsh on a pseudo-terminal, shown by the terminal page."""

    def __init__(self, home: Path, env: dict):
        self.out = bytearray()
        self.lock = threading.Lock()
        pid, fd = pty.fork()
        if pid == 0:  # child: become zsh
            os.chdir(home)
            os.execve("/bin/zsh", ["zsh", "-f", "-i"], env)
        self.pid, self.fd = pid, fd
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        while True:
            try:
                data = os.read(self.fd, 4096)
            except OSError:
                return
            if not data:
                return
            with self.lock:
                self.out.extend(data)
            if b"\x1b]11;?" in data:  # gh's background-colour question
                os.write(self.fd, b"\x1b]11;rgb:1e1e/1f1f/2222\x1b\\")

    def write(self, data: bytes):
        os.write(self.fd, data)

    def resize(self, cols: int, rows: int):
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def text(self) -> str:
        """Everything printed so far, without color and cursor codes."""
        with self.lock:
            raw = self.out.decode("utf-8", "replace")
        return ANSI.sub("", raw).replace("\r", "")

    def close(self):
        try:
            os.kill(self.pid, 9)
        except OSError:
            pass


def serve_terminal(shell: Shell, assets: Path) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, body: bytes, ctype: str):
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.startswith("/out"):
                start = int(self.path.split("from=")[1]) if "from=" in self.path else 0
                with shell.lock:
                    chunk = bytes(shell.out[start:])
                self._send(chunk, "application/octet-stream")
            elif self.path.lstrip("/") in XTERM:
                name = self.path.lstrip("/")
                ctype = "text/css" if name.endswith(".css") else "text/javascript"
                self._send((assets / name).read_bytes(), ctype)
            else:
                self._send(TERMINAL_PAGE.encode(), "text/html; charset=utf-8")

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if self.path == "/in":
                shell.write(body)
            elif self.path == "/resize":
                size = json.loads(body)
                shell.resize(size["cols"], size["rows"])
            self._send(b"", "text/plain")

    srv = ThreadingHTTPServer(("127.0.0.1", TERM_PORT), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


# ---------------------------------------------------------------- stand-ins

# Put first on the stand-in shell's PATH as "gh", so the video shows a made-up student
# (FAKE_USER) and never this Mac's own GitHub account:
#   * gh auth login runs the real gh up to GitHub's one-time code; when the video script
#     drops a flag file (the browser half, which can't be recorded), it is stopped and
#     the stand-in home counts as signed in. No real sign-in or token is used.
#   * gh auth status, gh auth setup-git and gh api user answer for the made-up student.
#   * the list of repos to pick from is a made-up team's, and cloning that team's repo
#     clones the throwaway repo instead (git's url.insteadOf).
GH_STAND_IN = r'''#!{python} -I
import json, os, subprocess, sys, time
from pathlib import Path
REAL = {real!r}
TEAM_REPOS = {repos!r}
USER = {user!r}
home = Path(os.environ["HOME"])
signed_in = home / ".demo-signed-in"
args = sys.argv[1:]
if args[:2] == ["auth", "status"]:
    sys.exit(0 if signed_in.exists() else 1)
if args[:2] == ["auth", "setup-git"]:
    sys.exit(0)
if args[:2] == ["api", "user"]:
    print(json.dumps(USER))
    sys.exit(0)
if args[:1] == ["api"] and len(args) > 1 and args[1].startswith("user/repos"):
    print("\n".join(TEAM_REPOS))
    sys.exit(0)
if args[:2] == ["repo", "clone"] and len(args) > 2 and args[2] in TEAM_REPOS:
    cmd = ["git", "clone", "-q", f"https://github.com/{{args[2]}}.git", *args[3:]]
    sys.exit(subprocess.run(cmd).returncode)
if args[:2] == ["auth", "login"] and "--web" in args:
    go = home / ".demo-signin"
    p = subprocess.Popen([REAL, *args])
    while p.poll() is None and not go.exists():
        time.sleep(0.2)
    if p.poll() is not None:
        sys.exit(p.returncode)
    time.sleep(0.3)
    p.terminate()
    p.wait()
    go.unlink()
    signed_in.touch()
    print("\u2713 Authentication complete.")
    print(f"\u2713 Logged in as {{USER['login']}}")
    sys.exit(0)
sys.exit(f"gh stand-in: gh {{' '.join(args)}} is not part of the video")
'''
FAKE_USER = {"login": "maya-lee-ftc", "name": "Maya Lee", "id": 12345678}

# Put first on PATH as "launchctl", so "start the helper at login" starts it the same
# way (the program in the launch agent file, its messages in its log file) but as a
# plain background process of this stand-in home: nothing is added to this Mac's own
# login items, and the helper only sees the stand-in home's folders.
LAUNCHCTL_STAND_IN = r'''#!{python} -I
import os, plistlib, signal, subprocess, sys
from pathlib import Path
pidfile = Path(os.environ["HOME"]) / ".demo-helper.pid"
args = sys.argv[1:]
def stop():
    if pidfile.exists():
        try:
            os.kill(int(pidfile.read_text()), signal.SIGTERM)
        except (OSError, ValueError):
            pass
        pidfile.unlink()
if args[:1] == ["bootout"]:
    had = pidfile.exists()
    stop()
    sys.exit(0 if had else 3)
if args[:1] == ["bootstrap"]:
    stop()
    job = plistlib.loads(Path(args[2]).read_bytes())
    log = open(job["StandardOutPath"], "ab")
    env = dict(os.environ, **job.get("EnvironmentVariables", {{}}))
    p = subprocess.Popen(job["ProgramArguments"], cwd=job.get("WorkingDirectory"), env=env,
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    pidfile.write_text(str(p.pid))
    sys.exit(0)
sys.exit(f"launchctl stand-in: {{' '.join(args)}} is not supported")
'''
TEAM_REPOS = [f"{TEAM}/team-12345-robot-code", f"{TEAM}/team-12345-cad", f"{TEAM}/outreach-website"]


def install_stand_ins(home: Path) -> Path:
    bin_dir = home / ".demo-bin"
    bin_dir.mkdir()
    real_gh = shutil.which("gh")
    if not real_gh:
        raise SystemExit("gh (GitHub CLI) is not installed")
    for name, text in (("gh", GH_STAND_IN.format(python=sys.executable, real=real_gh, repos=TEAM_REPOS, user=FAKE_USER)),
                       ("launchctl", LAUNCHCTL_STAND_IN.format(python=sys.executable))):
        f = bin_dir / name
        f.write_text(text)
        f.chmod(0o755)
    return bin_dir


def stop_stand_in_helper(home: Path) -> None:
    pidfile = home / ".demo-helper.pid"
    try:
        os.kill(int(pidfile.read_text()), 15)
    except (OSError, ValueError):
        pass


# ---------------------------------------------------------------- the recording

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--robot-repo", type=Path, required=True, help="a THROWAWAY robot repo clone")
    ap.add_argument("--code-from", type=Path, help="copy this tool folder's files over the clone")
    args = ap.parse_args()
    robot = args.robot_repo.expanduser().resolve()

    import imageio_ffmpeg
    from playwright.sync_api import expect, sync_playwright
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    vk.require_unlocked_screen()
    if lh_port_busy():
        raise SystemExit("Something is already using the helper's port 47821. Stop your own helper first.")
    out = TOOL_ROOT / "hub-backups" / f"setup-{lh.make_timestamp()}"
    assets = out / "xterm"
    assets.mkdir(parents=True)
    for name, url in XTERM.items():
        with urllib.request.urlopen(url, timeout=30) as r:
            (assets / name).write_bytes(r.read())

    # The stand-in home. It gets a copy of this Mac's GitHub login, so only its owner may
    # read it, and it is deleted however the script ends.
    if DEMO_HOME.exists():
        shutil.rmtree(DEMO_HOME)
    DEMO_HOME.mkdir(mode=0o700)
    atexit.register(shutil.rmtree, DEMO_HOME, ignore_errors=True)
    atexit.register(stop_stand_in_helper, DEMO_HOME)
    # The team's robot code repo "on GitHub" is really the throwaway clone.
    # This tool's repo is cloned from this checkout (its committed files), so the clone
    # needs no GitHub sign-in.
    (DEMO_HOME / ".gitconfig").write_text(f'[url "{robot}"]\n\tinsteadOf = {ROBOT_URL}\n'
                                          f'[url "{TOOL_ROOT}"]\n\tinsteadOf = {CLONE_URL}\n')
    bin_dir = install_stand_ins(DEMO_HOME)
    env = {
        "HOME": str(DEMO_HOME), "USER": "team", "LOGNAME": "team", "SHELL": "/bin/zsh",
        "TERM": "xterm-256color", "LANG": "en_US.UTF-8",
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "PYENV_ROOT": os.environ.get("PYENV_ROOT", str(Path.home() / ".pyenv")),
        "PYTHONDONTWRITEBYTECODE": "1",
        "GH_BROWSER": "true",  # never open this Mac's real browser
        "GH_NO_UPDATE_NOTIFIER": "1",
    }
    shell = Shell(DEMO_HOME, env)
    term_srv = serve_terminal(shell, assets)
    clone = DEMO_HOME / "robotics" / "ftc-control-hub-sync"

    def finish_sign_in_off_camera() -> None:
        """The browser half of the sign-in: tell the gh stand-in it's done."""
        (DEMO_HOME / ".demo-signin").touch()

    failed = None
    studio = None
    rects = {}
    with sync_playwright() as p:
        profile = Path(tempfile.mkdtemp(prefix="ftc-setup-profile-"))
        ctx = p.chromium.launch_persistent_context(
            str(profile), channel="chromium", headless=False, no_viewport=True, color_scheme="light",
            ignore_default_args=["--disable-extensions"],
            args=["--enable-unsafe-extension-debugging", "--no-first-run", "--no-default-browser-check",
                  "--hide-crash-restore-bubble", "--window-position=0,30", "--window-size=1200,760"],
        )
        cdp = ctx.browser.new_browser_cdp_session()
        browser_page = ctx.pages[0] if ctx.pages else ctx.new_page()
        browser_page.on("dialog", lambda d: d.dismiss())

        def pause(seconds: float) -> None:
            browser_page.wait_for_timeout(max(0.0, seconds) * 1000)

        studio = vk.Studio(ffmpeg, out, pause)
        say, title = studio.say, studio.title

        # The terminal gets its own window on top of the browser window, at the same place;
        # only its page is recorded.
        browser_page.goto("about:blank")
        term_url = f"http://127.0.0.1:{TERM_PORT}/"
        with ctx.expect_page(lambda pg: pg.url == term_url) as new_page:
            cdp.send("Target.createTarget", {"url": term_url, "newWindow": True})
        term_page = new_page.value
        term_page.wait_for_function("() => window.ready === true", timeout=20000)

        def place(page) -> None:
            """Fill the screen's free area, and wait until the window really has."""
            area = page.evaluate("() => ({x: screen.availLeft, y: screen.availTop, "
                                 "w: screen.availWidth, h: screen.availHeight})")
            # A CDP call can size any window, without an extension.
            s = ctx.new_cdp_session(page)
            wid = s.send("Browser.getWindowForTarget")["windowId"]
            s.send("Browser.setWindowBounds", {"windowId": wid, "bounds": {"windowState": "normal"}})
            s.send("Browser.setWindowBounds", {"windowId": wid, "bounds": {
                "left": area["x"], "top": area["y"], "width": area["w"], "height": area["h"]}})
            for _ in range(30):
                r = page.evaluate("() => [screenX, screenY, outerWidth, outerHeight]")
                if abs(r[2] - area["w"]) <= 2 and abs(r[3] - area["h"]) <= 2:
                    return
                pause(0.2)
            print(f"  (window is {r}, wanted {area})")

        def page_rect(page, viewport_only: bool) -> dict:
            r = page.evaluate("""() => ({x: screenX, y: screenY, w: outerWidth, h: outerHeight,
                                     iw: innerWidth, ih: innerHeight, sw: screen.width})""")
            if viewport_only:
                return {"x": r["x"], "y": r["y"] + r["h"] - r["ih"], "w": r["iw"], "h": r["ih"], "sw": r["sw"]}
            return {"x": r["x"], "y": r["y"], "w": r["w"], "h": r["h"], "sw": r["sw"]}

        def front(page) -> None:
            page.bring_to_front()
            vk.bring_to_front(page)
            pause(0.6)

        def term_type(text: str, enter: bool = True, delay: int = 45) -> None:
            term_page.keyboard.type(text, delay=delay)
            if enter:
                pause(0.3)
                term_page.keyboard.press("Enter")

        def wait_for(pattern: str, timeout: float = 60, since: int = 0) -> re.Match:
            deadline = time.time() + timeout
            while time.time() < deadline:
                m = re.search(pattern, shell.text()[since:])
                if m:
                    return m
                pause(0.2)
            raise RuntimeError(f"terminal never showed {pattern!r}:\n{shell.text()[since:][-1500:]}")

        def run(cmd: str, timeout: float = 60) -> str:
            """Type a command, wait for the prompt to come back, return what it printed."""
            start = len(shell.text())
            term_type(cmd)
            pause(0.4)
            deadline = time.time() + timeout
            while time.time() < deadline:
                text = shell.text()[start:]
                if "\n" in text and PROMPT_RE.search(text.rstrip(" ") + " "):
                    return text
                pause(0.2)
            raise RuntimeError(f"{cmd!r} did not finish")

        pointer = vk.Pointer(browser_page, pause)
        try:
            # ---- off camera: prompt, window sizes ----------------------------------
            place(browser_page)
            place(term_page)
            pause(1.0)
            wait_for(r"%\s*$", timeout=20)  # zsh's own first prompt
            for _ in range(3):
                since = len(shell.text())
                shell.write(b"PROMPT='%F{green}team-laptop%f %F{cyan}%~%f %% '; clear\n")
                try:
                    wait_for(r"team-laptop ~ % *$", timeout=5, since=since)
                    break
                except RuntimeError:
                    pause(1.0)
            else:
                raise RuntimeError("the stand-in shell's prompt did not change")
            rects["term"] = page_rect(term_page, viewport_only=True)
            rects["browser"] = page_rect(browser_page, viewport_only=False)
            front(term_page)
            term_page.click("#term")

            # ---- on camera -------------------------------------------------------
            studio.start(crop="term")
            title("Setting up Salsanator (Mac)")
            pause(0.4)
            say("Each student does this once per laptop, logged in as themselves. "
                "It takes three steps.")

            title("Step 1 of 3 · Get this tool")
            say("Open Terminal. Make a robotics folder and download this tool into it with git clone.",
                wait=False)
            run("mkdir robotics")
            run("cd robotics")
            run(f"git clone {CLONE_URL}", timeout=120)
            if args.code_from:
                src = args.code_from.expanduser().resolve()
                subprocess.run(["rsync", "-a", "--exclude", ".git", "--exclude", "hub-backups",
                                "--exclude", "config.local.json", "--exclude", "demo-wifi.local.json", "--exclude", "__pycache__",
                                "--exclude", ".pytest_cache", f"{src}/", f"{clone}/"], check=True)
            run("cd ftc-control-hub-sync")
            pause(studio_wait(studio) - 4)

            title("Step 2 of 3 · Run the setup")
            say("Now run the setup: bash setup.sh. On Windows, double-click setup-windows.cmd instead.",
                wait=False)
            pause(1.0)
            start = len(shell.text())
            term_type("bash setup.sh")
            wait_for(r"Step 1 of 6", since=start, timeout=60)
            pause(0.8)
            say("It checks for Python, Git, adb and GitHub's gh tool, and asks before installing "
                "any that are missing. Here they're all installed already.", wait=False)
            m_q = wait_for(r"Authenticate Git with your GitHub credentials|one-time code", since=start, timeout=60)
            pause(studio_wait(studio) - 1)
            say("Then it signs you in to GitHub. Press Enter to say yes.", wait=False)
            if "Authenticate Git" in m_q.group(0):
                pause(2.2)
                term_page.keyboard.press("Enter")
            wait_for(r"one-time code", since=start, timeout=60)
            pause(1.2)
            say("gh shows a one-time code. Press Enter, and GitHub opens in your browser: log in, "
                "type the code, and click Authorize. We do that part off camera.", wait=False)
            pause(2.5)
            term_page.keyboard.press("Enter")
            pause(studio_wait(studio) - 2.5)
            finish_sign_in_off_camera()
            wait_for(r"Your backups will say: by", since=start, timeout=60)
            pause(0.5)
            say("Signed in. Your backups will be labelled with your GitHub username, not your real name.")
            wait_for(r"Type a number", since=start, timeout=60)
            pause(0.5)
            say("Pick your team's robot code repo from the list. Ours is number 1, so press Enter.",
                wait=False)
            pause(studio_wait(studio) - 1)
            term_page.keyboard.press("Enter")
            wait_for(r"Start the helper now and every time you log in", since=start, timeout=120)
            pause(0.5)
            say("It downloads the repo next to this tool and writes the settings file. "
                "Nobody has to edit it.", wait=False)
            pause(studio_wait(studio))
            say("Say yes to start the helper now and every time you log in. The helper is the part "
                "that talks to the Hub and to Git.", wait=False)
            pause(studio_wait(studio) - 1)
            term_page.keyboard.press("Enter")
            wait_for(r"All set\.", since=start, timeout=60)
            for _ in range(50):
                try:
                    urllib.request.urlopen("http://127.0.0.1:47821/status", timeout=1)
                    break
                except Exception:
                    pause(0.2)
            pause(0.5)
            say("All set. The last step it can't do for you: add the browser extension.")

            # ---- the browser ------------------------------------------------------
            title("Step 3 of 3 · Add the browser extension")
            front(browser_page)
            studio.crop("browser")
            browser_page.goto("chrome://extensions")
            pointer.show()
            say("In Chrome, go to chrome://extensions.", wait=False)
            pause(2.0)
            dev = browser_page.locator("extensions-manager extensions-toolbar #devMode")
            say("Turn on Developer mode, in the top right corner.", wait=False)
            pointer.click(dev)
            load = browser_page.locator("extensions-manager extensions-toolbar #loadUnpacked")
            expect(load).to_be_visible(timeout=5000)
            pause(1.0)
            # macOS's folder picker cannot be driven from here: catch the click, and load the
            # folder through the DevTools protocol instead.
            browser_page.evaluate("""() => {
                chrome.developerPrivate.loadUnpacked = (...a) => {
                    window.tutLoadClicked = true;
                    const cb = a.find(x => typeof x === 'function');
                    return new Promise(r => { window.tutLoaded = () => { r(); if (cb) cb(); }; });
                };
            }""")
            say("Click Load unpacked. In the folder picker, open robotics, then ftc-control-hub-sync, "
                "pick the extension folder, and click Select.", wait=False)
            pointer.click(load)
            pause(studio_wait(studio) - 1.5)
            ext_id = cdp.send("Extensions.loadUnpacked", {"path": str(clone / "extension")})["id"]
            browser_page.evaluate("() => window.tutLoaded && window.tutLoaded()")
            card = browser_page.locator("extensions-manager extensions-item-list extensions-item").first
            expect(card).to_be_visible(timeout=10000)
            browser_page.evaluate(
                """id => new Promise(r => chrome.developerPrivate.updateExtensionConfiguration(
                    {extensionId: id, pinnedToToolbar: true}, r))""", ext_id)
            pointer.move_to(card, dx=0.9, dy=0.9)
            say("There it is: Salsanator. Click the puzzle piece in the toolbar and pin it, "
                "so its button is always there.")

            say("Join your robot's Wi-Fi, open the Hub's page at 192.168.43.1:8080, "
                "and click Salsanator's button.", wait=False)
            browser_page.goto(BLOCKS_LIST, wait_until="commit")
            pause(studio_wait(studio) - 1.5)
            pointer.show()
            # A hidden extension page opens the real toolbar popup and reaches into it.
            driver_url = f"chrome-extension://{ext_id}/manifest.json"
            with ctx.expect_page(lambda pg: pg.url == driver_url) as new_driver:
                cdp.send("Target.createTarget", {"url": driver_url, "newWindow": True})
            win = new_driver.value
            win.wait_for_load_state()
            win.evaluate("() => chrome.windows.getCurrent(w => chrome.windows.update(w.id, {state: 'minimized'}))")
            hub_window_id = win.evaluate(
                """() => new Promise(r => chrome.tabs.query({url: 'http://192.168.43.1:8080/*'},
                    t => r(t.length ? t[0].windowId : null)))""")
            assert hub_window_id, "the Hub tab is not open"
            front(browser_page)
            pop = vk.Popup(win, hub_window_id, highlight=True, pause=pause)
            setup_url = f"chrome-extension://{ext_id}/onboarding.html"
            # The popup opens the setup page by itself and closes, so open it without
            # waiting for it like pop.open() does.
            with ctx.expect_page(lambda pg: pg.url.startswith(setup_url), timeout=20000) as new_setup:
                win.evaluate("""async wid => {
                    await new Promise(r => chrome.windows.update(wid, {focused: true}, r));
                    await chrome.action.openPopup({windowId: wid});
                }""", hub_window_id)
            ob = new_setup.value
            ob.wait_for_load_state()
            ob_pointer = vk.Pointer(ob, pause)
            form = ob.locator("#setupForm")
            expect(form).to_be_visible(timeout=20000)
            repo_radio = ob.locator("#repoList input[type=radio]").first
            expect(repo_radio).to_be_checked(timeout=10000)
            ob_pointer.show()
            say("The first time, it opens its setup page. Three questions, about a minute.")
            ob_pointer.move_to(ob.locator("#repoList .repo").first, dx=0.75, dy=0.5)
            say("1. Where is your team's robot code? The repo setup downloaded is already picked.",
                wait=False)
            pause(studio_wait(studio))
            ob_pointer.move_to(ob.locator("#checks"), dx=0.6, dy=0.5)
            say("It checks that Git and adb are installed, and whose name goes on your backups.",
                wait=False)
            pause(studio_wait(studio))
            auto = ob.locator("#autoWifiCheck")
            say("2. Which Wi-Fi networks do you use? It sees this laptop is on the robot's Wi-Fi "
                f"right now, {HUB_SSID}, and fills it in.", wait=False)
            hub_box = ob.locator("#hubSsidInput")
            if ob.locator("#wifiNow").is_visible():
                ob_pointer.move_to(ob.locator("#wifiNow"), dx=0.4, dy=0.5)
            if hub_box.input_value() != HUB_SSID:  # the helper could not tell: type it
                ob_pointer.click(hub_box, dx=0.3)
                hub_box.fill("")
                hub_box.press_sequentially(HUB_SSID, delay=70)
            else:
                ob_pointer.move_to(hub_box, dx=0.3)
            pause(studio_wait(studio) - 1)
            say("Type the Wi-Fi you use for the internet.", wait=False)
            net_box = ob.locator("#internetSsidInput")
            ob_pointer.click(net_box, dx=0.3)
            net_box.fill("")
            net_box.press_sequentially(INTERNET_SSID, delay=90)
            pause(1.0)
            if ob.locator("#hubPasswordInput").is_visible():
                say("On a Mac, also type each Wi-Fi's password, so it can switch. "
                    "They stay on this laptop.", wait=False)
                for box in ("#hubPasswordInput", "#internetPasswordInput"):
                    ob_pointer.click(ob.locator(box), dx=0.3)
                    ob.locator(box).press_sequentially("not-a-real-one", delay=60)  # shows as dots
                    pause(0.4)
                pause(max(0.5, studio_wait(studio) - 3.5))
            say("Leave Switch Wi-Fi ticked. When you back up, Salsanator hops to the internet Wi-Fi "
                "to reach GitHub, then comes right back to the robot.", wait=False)
            ob_pointer.move_to(auto, dx=0.05)
            if not auto.is_checked():
                ob_pointer.click(auto)
            pause(studio_wait(studio) - 1)
            push = ob.locator("#pushCheck")
            ob_pointer.move_to(push)
            if not push.is_checked():
                ob_pointer.click(push)
            say("3. Send backups to GitHub? Yes, so the whole team gets them. "
                "It's ticked because the repo is on GitHub.", wait=False)
            pause(studio_wait(studio))
            say("Click Finish setup. The helper and the extension share a secret token by themselves: "
                "nothing to copy or paste.", wait=False)
            ob_pointer.click(ob.locator("#finishBtn"))
            expect(ob.locator("#doneCard")).to_be_visible(timeout=30000)
            ob_pointer.move_to(ob.locator("#doneCard h2"))
            pause(studio_wait(studio) - 1.5)
            ob_pointer.click(ob.locator("#closeBtn"))
            pause(1.0)
            front(browser_page)
            pointer.show()
            say("Back on the Hub's page, click Salsanator's button again.", wait=False)
            pause(1.5)
            pop.open()
            pop.text_is("#connText", f"Connected to {HUB_SSID}", 20)
            pause(studio_wait(studio) - 2.5)
            say(f"The light at the top is green, and it names the robot: {HUB_SSID}, after its Control Hub. "
                "The helper is running and the Hub is reachable.", extra=0.3)
            title("You're set up!")
            say("Next, watch the tutorial to learn how to back up your code and get old versions back.",
                extra=0.3)
            pop.close()
        except Exception as e:
            failed = f"{type(e).__name__}: {e}"
            traceback.print_exc()
        finally:
            studio.stop()
            ctx.close()

    stop_stand_in_helper(DEMO_HOME)
    shell.close()
    term_srv.shutdown()
    shutil.rmtree(DEMO_HOME, ignore_errors=True)

    if len(rects) == 2:
        final = studio.render(out / "setup.mp4", rects)
        print(f"Video: {final}")
    if failed:
        print(f"FAILED: {failed}")
        return 1
    return 0


def lh_port_busy() -> bool:
    import socket
    try:
        with socket.create_connection(("127.0.0.1", 47821), timeout=0.5):
            return True
    except OSError:
        return False


def studio_wait(studio: vk.Studio) -> float:
    return vk.reading_time(studio.subs[-1][2]) if studio.subs else 2.0


if __name__ == "__main__":
    sys.exit(main())
