#!/usr/bin/env python3
"""Records the install-and-setup video (macOS), on a real Control Hub.

What it shows, with a title band and commentary above the picture:

  1. Check that Python, Git, adb and GitHub's gh are installed (a mentor, once per laptop)
  2. Sign in and get the code: gh auth login, git clone this tool and the team's robot
     code repo, use_my_github_name.py, pull.rebase
  3. Make the config file: copy the example, make a token, edit it in nano
  4. Start the helper
  5. Add the browser extension (chrome://extensions, Developer mode, Load unpacked)
  6. Paste the token: the extension says Connected to robot; tick Push to GitHub

The terminal is a real zsh in a stand-in home folder, so nothing from this Mac's own
account shows: it is drawn in the browser by xterm.js and recorded like the rest. Run on a
Mac on the Hub's Wi-Fi, with internet for the clone, and nothing covering the browser
window (about 4 minutes):

    python3 scripts/setup_video.py --robot-repo ~/code/zz-throwaway-robot

--robot-repo stands in for the team's robot code repo on GitHub: the video clones
https://github.com/YOUR-TEAM/team-12345-robot-code.git, which Git quietly reads from that
folder instead (url.insteadOf). --code-from copies this folder's current files over the
fresh clone of this tool (for recording before a branch is merged); the video still shows
the clone.

gh auth login is real up to GitHub's one-time code. The browser half of the sign-in can't
be recorded without a real account's password, so the subtitle explains it, and the script
signs the stand-in home in off camera with this Mac's own gh login (gh auth token, stored
only in the stand-in home, never shown). gh auth status and use_my_github_name.py then
show that account's GitHub username and profile name.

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
ROBOT_URL = "https://github.com/YOUR-TEAM/team-12345-robot-code.git"
ROBOT_DIR = "team-12345-robot-code"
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
    # The team's robot code repo "on GitHub" is really the throwaway clone.
    (DEMO_HOME / ".gitconfig").write_text(f'[url "{robot}"]\n\tinsteadOf = {ROBOT_URL}\n')
    gh = shutil.which("gh")
    if not gh:
        raise SystemExit("gh (GitHub CLI) is not installed")
    env = {
        "HOME": str(DEMO_HOME), "USER": "team", "LOGNAME": "team", "SHELL": "/bin/zsh",
        "TERM": "xterm-256color", "LANG": "en_US.UTF-8",
        "PATH": os.environ["PATH"], "PYENV_ROOT": os.environ.get("PYENV_ROOT", str(Path.home() / ".pyenv")),
        "PYTHONDONTWRITEBYTECODE": "1",
        "GH_BROWSER": "true",  # never open this Mac's real browser
        "GH_NO_UPDATE_NOTIFIER": "1",
    }
    shell = Shell(DEMO_HOME, env)
    term_srv = serve_terminal(shell, assets)
    clone = DEMO_HOME / "robotics" / "ftc-control-hub-sync"

    def sign_in_off_camera() -> None:
        """Sign the stand-in home in to GitHub with this Mac's own gh login."""
        token = subprocess.run([gh, "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()
        quiet = dict(env, GH_BROWSER="true")
        subprocess.run([gh, "auth", "login", "--hostname", "github.com", "--git-protocol", "https",
                        "--insecure-storage", "--with-token"], input=token, text=True, env=quiet,
                       check=True, capture_output=True)
        subprocess.run([gh, "auth", "setup-git"], env=quiet, check=True, capture_output=True)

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
            browser_page.wait_for_timeout(seconds * 1000)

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

        def term_type(text: str, enter: bool = True, delay: int = 55) -> None:
            term_page.keyboard.type(text, delay=delay)
            if enter:
                pause(0.35)
                term_page.keyboard.press("Enter")

        def wait_for(pattern: str, timeout: float = 60, since: int = 0) -> re.Match:
            deadline = time.time() + timeout
            while time.time() < deadline:
                m = re.search(pattern, shell.text()[since:])
                if m:
                    return m
                pause(0.2)
            raise RuntimeError(f"terminal never showed {pattern!r}")

        def run(cmd: str, timeout: float = 60) -> str:
            """Type a command, wait for the prompt to come back, return what it printed."""
            start = len(shell.text())
            term_type(cmd)
            pause(0.5)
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
            shell.write(b"PROMPT='%F{green}team-laptop%f %F{cyan}%~%f %% '; clear\n")
            wait_for(r"team-laptop")
            rects["term"] = page_rect(term_page, viewport_only=True)
            rects["browser"] = page_rect(browser_page, viewport_only=False)
            front(term_page)
            term_page.click("#term")

            # ---- on camera -------------------------------------------------------
            studio.start(crop="term")
            title("Setting up Robot Code Backup (Mac)")
            pause(0.5)
            say("A mentor installs the tools once on each laptop. Then each student does the rest once, "
                "logged in to the laptop as themselves.")
            say("Everything you type is in the README too, so you can copy and paste.")

            title("Step 1 of 6 · Install the tools (mentor, once per laptop)")
            say("Open Terminal. You need Python 3.10 or newer, Git, adb, which talks to the Control Hub, "
                "and gh, GitHub's sign-in tool.", wait=False)
            pause(2.0)
            run("python3 --version")
            run("git --version")
            run("adb version")
            run("gh --version")
            say("All four answer with a version, so they're installed. If one is missing, install it "
                "with Homebrew: the README has the exact commands, also for Windows.")

            title("Step 2 of 6 · Sign in and get the code")
            say("From here on, it's you, the student, logged in as yourself. "
                "First, sign in to GitHub: gh auth login.", wait=False)
            pause(1.5)
            pause(studio_wait(studio) - 1.5)
            start = len(shell.text())
            term_type("gh auth login")
            say("It asks four questions. Press Enter for each one: GitHub.com, HTTPS, Yes, "
                "and Login with a web browser.", wait=False)
            for question in ("Where do you use GitHub", "preferred protocol",
                             "Authenticate Git with your GitHub credentials",
                             "How would you like to authenticate"):
                wait_for(re.escape(question), since=start, timeout=30)
                pause(2.6)
                term_page.keyboard.press("Enter")
            wait_for(r"one-time code", since=start, timeout=60)
            pause(1.5)
            say("gh shows a one-time code. Press Enter, and GitHub opens in your browser: log in, "
                "type the code, and click Authorize. We do that part off camera.")
            term_page.keyboard.press("Control+C")
            sign_in_off_camera()
            pause(1.0)
            run("clear")
            say("Back in the terminal, check it worked.", wait=False)
            out_status = run("gh auth status", timeout=60)
            assert "Logged in to github.com" in out_status, out_status
            pause(studio_wait(studio))
            say("Make a robotics folder, and download two Git repos into it with git clone: "
                "this tool,", wait=False)
            run("mkdir robotics")
            run("cd robotics")
            run(f"git clone {CLONE_URL}", timeout=120)
            if args.code_from:
                src = args.code_from.expanduser().resolve()
                subprocess.run(["rsync", "-a", "--exclude", ".git", "--exclude", "hub-backups",
                                "--exclude", "config.local.json", "--exclude", "__pycache__",
                                "--exclude", ".pytest_cache", f"{src}/", f"{clone}/"], check=True)
            pause(1.0)
            say("and your team's robot code repo. Use your team's address from GitHub.", wait=False)
            run(f"git clone {ROBOT_URL}", timeout=120)
            run("ls")
            pause(studio_wait(studio) - 2)
            run("cd ftc-control-hub-sync")
            say("Now label your backups with your name from GitHub.", wait=False)
            start = len(shell.text())
            run("python3 scripts/use_my_github_name.py", timeout=60)
            wait_for(r"Your backups will say: by", since=start)
            pause(studio_wait(studio))
            say("Last, make git pull simple, for when you pull by hand.", wait=False)
            run("git config --global pull.rebase true")
            pause(studio_wait(studio) - 1)

            title("Step 3 of 6 · Make your config file")
            say("Copy the example config file to config.local.json.", wait=False)
            run("cp config.local.example.json config.local.json")
            pause(2.0)
            say("Make a secret token: a password that only the helper and your extension know.", wait=False)
            pause(1.0)
            start = len(shell.text())
            run('python3 -c "import secrets; print(secrets.token_hex(16))"')
            token = wait_for(r"\b([0-9a-f]{32})\b", since=start).group(1)
            pause(1.5)
            say("Open the config file in a text editor. Here we use nano.", wait=False)
            pause(1.0)
            term_type("nano config.local.json")
            wait_for(r"helper_token", since=start)
            pause(2.0)
            say("Replace the helper_token line with your token.", wait=False)
            term_page.keyboard.press("Control+W")
            pause(0.4)
            term_type("helper_token", delay=40)
            pause(0.6)
            term_page.keyboard.press("Control+K")
            pause(0.6)
            term_type(f'    "helper_token": "{token}",', delay=25)
            pause(2.0)
            say("Set code_repo_path to the folder of your team's robot code repo, from Step 2.", wait=False)
            term_page.keyboard.press("Control+W")
            pause(0.4)
            term_type("code_repo_path", delay=40)
            pause(0.6)
            term_page.keyboard.press("Control+K")
            pause(0.6)
            term_type(f'    "code_repo_path": "~/robotics/{ROBOT_DIR}",', delay=35)
            pause(2.5)
            say("Save with Control-O and Enter, then leave nano with Control-X.", wait=False)
            term_page.keyboard.press("Control+O")
            pause(1.0)
            term_page.keyboard.press("Enter")
            pause(1.2)
            term_page.keyboard.press("Control+X")
            pause(1.5)
            run("cat config.local.json")
            cfg = json.loads((clone / "config.local.json").read_text())
            assert cfg["helper_token"] == token and cfg["code_repo_path"] == f"~/robotics/{ROBOT_DIR}", cfg
            pause(studio_wait(studio))

            title("Step 4 of 6 · Start the helper")
            say("Start the helper. It's the part that talks to the Hub and to Git. "
                "Leave this window open while you work.", wait=False)
            pause(1.0)
            start = len(shell.text())
            term_type("python3 scripts/local_helper.py")
            wait_for(r"listening on http://127\.0\.0\.1:47821", since=start, timeout=30)
            pause(studio_wait(studio))

            # ---- the browser ------------------------------------------------------
            title("Step 5 of 6 · Add the browser extension")
            front(browser_page)
            studio.crop("browser")
            browser_page.goto("chrome://extensions")
            pointer.show()
            say("In Chrome, go to chrome://extensions.", wait=False)
            pause(2.5)
            dev = browser_page.locator("extensions-manager extensions-toolbar #devMode")
            say("Turn on Developer mode, in the top right corner.", wait=False)
            pointer.click(dev)
            load = browser_page.locator("extensions-manager extensions-toolbar #loadUnpacked")
            expect(load).to_be_visible(timeout=5000)
            pause(1.5)
            # macOS's folder picker cannot be driven from here: catch the click, and load the
            # folder through the DevTools protocol instead.
            browser_page.evaluate("""() => {
                chrome.developerPrivate.loadUnpacked = (...a) => {
                    window.tutLoadClicked = true;
                    const cb = a.find(x => typeof x === 'function');
                    return new Promise(r => { window.tutLoaded = () => { r(); if (cb) cb(); }; });
                };
            }""")
            say("Click Load unpacked. In the folder picker, open ftc-control-hub-sync, "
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
            say("There it is: FTC Control Hub Sync & Backup. Its icon is in the toolbar. "
                "If not, click the puzzle piece and pin it.")

            title("Step 6 of 6 · Paste the token")
            say("Join your robot's Wi-Fi, and open the Hub's page at 192.168.43.1:8080.", wait=False)
            browser_page.goto(BLOCKS_LIST, wait_until="commit")
            pause(studio_wait(studio))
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
            say("Click the extension's icon.", wait=False)
            pause(1.0)
            pop.open()
            pop.visible("#tokenWarning", True, 10)
            say("The first time, it asks for the token. More options is already open.")
            say("Paste the same token you put in config.local.json.", wait=False)
            pop.show("#tokenInput")
            pop.type("#tokenInput", token, delay=0.02)
            pop.visible("#tokenWarning", False, 10)
            pause(1.0)
            pop.click("#settingsDrawer summary")
            pop.top()
            pop.text_is("#connText", "Connected to robot", 20)
            say("The light at the top turns green: Connected to robot. "
                "That means the helper is running and the Hub is reachable.", extra=0.5)
            pop.click("#settingsDrawer summary")
            pop.show("#pushCheck")
            say("Your team keeps its code on GitHub? Tick Push to GitHub after each backup, "
                "so every backup goes to your team's repo too.", wait=False)
            pop.check("#pushCheck")
            pause(studio_wait(studio) + 0.5)
            pop.click("#settingsDrawer summary")
            pop.top()
            title("You're set up!")
            say("Next, watch the tutorial to learn how to back up your code and get old versions back.",
                extra=0.5)
            pop.close()
        except Exception as e:
            failed = f"{type(e).__name__}: {e}"
            traceback.print_exc()
        finally:
            studio.stop()
            ctx.close()

    shell.write(b"\x03")  # stop the helper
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


def studio_wait(studio: vk.Studio) -> float:
    return vk.reading_time(studio.subs[-1][2]) if studio.subs else 2.0


if __name__ == "__main__":
    sys.exit(main())
