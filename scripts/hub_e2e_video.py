#!/usr/bin/env python3
"""Real-Hub end-to-end run of the browser extension, recorded on video.

Opens a visible Chromium window with the extension pinned to the toolbar,
drives the real Control Hub's Blocks editor, and opens the extension's real
toolbar popup for each step, with the helper running against a THROWAWAY
robot repo. The screen is recorded and cropped to the browser window, so keep
other windows and notifications out of the way while it runs (about 4 minutes):

    python3 scripts/hub_e2e_video.py --robot-repo ~/zz-throwaway-robot

Needs: macOS, the laptop on the Hub's Wi-Fi, Playwright with Chromium
(python3 -m pip install playwright && python3 -m playwright install chromium),
imageio-ffmpeg (python3 -m pip install imageio-ffmpeg) for the screen
recording, and Screen Recording permission for the terminal app.

It works on a demo program, ZZTest_Demo (a copy of a gamepad-only program
already on the Hub), and deletes every file it made on the Hub at the end.
Your own programs are only read.

How the popup is driven: chrome.action.openPopup() opens the real toolbar
popup, and a hidden extension page reaches into it with
chrome.extension.getViews({type: "popup"}) to type, click and read, the same
DOM events a click makes. Playwright drives the Hub page itself.

Output, in hub-backups/e2e-<time>/ (ignored by Git):
  e2e.mp4       the browser window, with the toolbar popup open in each step
  report.md     each step, PASS or FAIL, and where it starts in the video
  shots/        a screenshot of the Hub page after each step
  screen.mp4    the uncropped screen recording
"""
from __future__ import annotations

import argparse
import json
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import local_helper as lh  # noqa: E402

TOOL_ROOT = HERE.parent
EXT_DIR = TOOL_ROOT / "extension"
HUB = "http://192.168.43.1:8080"
TARGET = "192.168.43.1:5555"
BLOCKS = "/sdcard/FIRST/blocks"
DEMO = f"ZZTest_Demo{datetime.now():%H%M%S}"  # new each run, so it starts out never backed up
HELPER_PORT = 47821
WINDOW = {"left": 0, "top": 30, "width": 1440, "height": 860}

POPUP_JS = """([op, sel, val]) => {
    const w = chrome.extension.getViews({type: 'popup'})[0];
    if (!w) return {missing: true};
    const d = w.document;
    const el = sel ? d.querySelector(sel) : null;
    const vis = e => !!e && !e.hidden && e.getClientRects().length > 0;
    const need = () => { if (!el) throw new Error('popup has no ' + sel); };
    switch (op) {
        case 'text': return {v: el ? el.innerText : null};
        case 'visible': return {v: vis(el)};
        case 'value': return {v: el ? el.value : null};
        case 'count': return {v: d.querySelectorAll(sel).length};
        case 'enabled': return {v: !!el && !el.disabled};
        case 'open': return {v: !!el && el.open};
        case 'fill':
            need(); el.focus(); el.value = val;
            el.dispatchEvent(new w.Event('input', {bubbles: true}));
            el.dispatchEvent(new w.Event('change', {bubbles: true}));
            return {v: true};
        case 'click': need(); el.scrollIntoView({block: 'nearest'}); el.click(); return {v: true};
        case 'check': need(); if (!el.checked) el.click(); return {v: true};
        case 'select':
            need(); el.value = val;
            el.dispatchEvent(new w.Event('change', {bubbles: true}));
            return {v: true};
        case 'show': need(); el.scrollIntoView({block: 'center'}); return {v: true};
        case 'close': w.close(); return {v: true};
    }
    throw new Error('unknown op ' + op);
}"""


def hub_page_url(page: str) -> str:
    return f"{HUB}/?page={page}&pop=true"


class Popup:
    """The extension's real toolbar popup, opened and read through a hidden extension page."""

    def __init__(self, driver, window_id: int):
        self.driver = driver
        self.window_id = window_id

    def _call(self, op: str, sel: str | None = None, val=None):
        r = self.driver.evaluate(POPUP_JS, [op, sel, val])
        if r.get("missing"):
            raise RuntimeError("the popup is not open")
        return r["v"]

    def is_open(self) -> bool:
        return not self.driver.evaluate(POPUP_JS, ["count", "body", None]).get("missing")

    def open(self) -> None:
        """Close and reopen it, like a student clicking the toolbar icon."""
        if self.is_open():
            self._call("close")
            time.sleep(0.6)
        self.driver.evaluate("wid => chrome.action.openPopup({windowId: wid})", self.window_id)
        self.wait("count", "#helperBadge", lambda v: v == 1, 10, "popup to open")
        time.sleep(1.2)  # let it poll the helper once

    def ensure_open(self) -> None:
        if not self.is_open():
            self.open()

    def wait(self, op, sel, pred, timeout: float, what: str):
        deadline = time.time() + timeout
        last = None
        while True:
            try:
                last = self._call(op, sel)
                if pred(last):
                    return last
            except RuntimeError:
                self.ensure_open()  # it closed (focus moved); reopen and keep checking
            if time.time() > deadline:
                raise AssertionError(f"timed out waiting for {what}; last {sel} {op} = {last!r}")
            time.sleep(0.3)

    def text_is(self, sel, text, timeout=15.0):
        return self.wait("text", sel, lambda v: (v or "").strip() == text, timeout, f"{sel} == {text!r}")

    def text_has(self, sel, text, timeout=15.0):
        return self.wait("text", sel, lambda v: text in (v or ""), timeout, f"{sel} contains {text!r}")

    def visible(self, sel, want=True, timeout=15.0):
        return self.wait("visible", sel, lambda v: v is want, timeout, f"{sel} visible={want}")

    def type(self, sel, text):
        for i in range(1, len(text) + 1):
            self._call("fill", sel, text[:i])
            time.sleep(0.03)

    def click(self, sel):
        self._call("click", sel)

    def check(self, sel):
        self._call("check", sel)

    def select(self, sel, value):
        self._call("select", sel, value)

    def show(self, sel):
        self._call("show", sel)

    def value(self, sel):
        return self._call("value", sel)

    def text(self, sel):
        return self._call("text", sel)


class Run:
    def __init__(self, args, out: Path):
        self.args = args
        self.out = out
        self.shots = out / "shots"
        self.shots.mkdir(parents=True)
        self.steps: list[dict] = []
        self.t0 = 0.0  # when the screen recording started
        self.hub = None
        self.caption_text = ""

    # ---- adb --------------------------------------------------------------

    def adb(self, *args: str) -> tuple[int, str, str]:
        return lh.run_cmd([self.args.adb, "-s", TARGET, *args], timeout=60)

    def hub_names(self) -> list[str]:
        rc, out, err = self.adb("shell", "ls", "-1", BLOCKS)
        if rc != 0:
            raise RuntimeError(f"ls {BLOCKS} failed: {err}")
        return [n.strip() for n in out.splitlines() if n.strip()]

    def hub_read(self, name: str) -> bytes:
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "f"
            rc, out, err = self.adb("pull", f"{BLOCKS}/{name}", str(local))
            if rc != 0:
                raise RuntimeError(f"pull {name} failed: {out} {err}")
            return local.read_bytes()

    def hub_write(self, name: str, data: bytes) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / name
            local.write_bytes(data)
            rc, out, err = self.adb("push", str(local), f"{BLOCKS}/{name}")
            if rc != 0:
                raise RuntimeError(f"push {name} failed: {out} {err}")

    def hub_remove(self, name: str) -> None:
        self.adb("shell", "rm", "-f", f"'{BLOCKS}/{name}'")

    # ---- captions and steps -------------------------------------------------

    def pause(self, seconds: float) -> None:
        """Wait while letting Playwright process browser events (time.sleep would not)."""
        if self.hub is not None:
            self.hub.wait_for_timeout(seconds * 1000)
        else:
            time.sleep(seconds)

    def caption(self, text: str | None = None) -> None:
        if text is not None:
            self.caption_text = text
        try:
            self.hub.evaluate(
                """t => {
                    let c = document.getElementById('e2eCaption');
                    if (!c) {
                        c = document.createElement('div');
                        c.id = 'e2eCaption';
                        c.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:2147483647;' +
                            'background:rgba(17,24,39,.92);color:#fff;font:600 22px/1.35 system-ui,sans-serif;' +
                            'padding:12px 18px;pointer-events:none';
                        document.body.appendChild(c);
                    }
                    c.textContent = t;
                }""",
                self.caption_text,
            )
        except Exception:
            pass  # page mid-navigation; the next caption() puts it back

    def step(self, title: str, fn) -> bool:
        start = time.time() - self.t0
        print(f"\n=== {title} ===", flush=True)
        self.caption(title)
        self.pause(1.5)
        ok, detail = True, ""
        try:
            detail = fn() or ""
        except Exception as e:  # keep going: later steps and clean-up still run
            ok = False
            detail = f"{type(e).__name__}: {e}".splitlines()[0][:400]
            traceback.print_exc()
        self.caption(f"{'PASS' if ok else 'FAIL'} - {title}")
        self.pause(2.5)
        n = len(self.steps) + 1
        try:
            self.hub.screenshot(path=str(self.shots / f"{n:02d}-hub.png"))
        except Exception:
            pass
        self.steps.append({"n": n, "title": title, "ok": ok, "detail": detail, "at": start})
        print(f"  [{'PASS' if ok else 'FAIL'}] {detail}", flush=True)
        return ok


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True).stdout.strip()


def start_screen_recording(ffmpeg: str, path: Path) -> subprocess.Popen:
    proc = subprocess.Popen(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "avfoundation",
         "-pixel_format", "nv12", "-capture_cursor", "1", "-framerate", "15",
         "-i", "Capture screen 0:none", "-c:v", "libx264", "-preset", "ultrafast",
         "-pix_fmt", "yuv420p", str(path)],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    time.sleep(2.0)
    if proc.poll() is not None:
        raise RuntimeError("screen recording did not start: " + proc.stderr.read().decode()[-400:])
    return proc


def stop_screen_recording(proc: subprocess.Popen) -> None:
    try:
        proc.communicate(b"q", timeout=30)
    except subprocess.TimeoutExpired:
        proc.terminate()
        proc.wait(10)


def video_size(ffmpeg: str, path: Path) -> tuple[int, int]:
    r = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Video:.*?(\d{3,5})x(\d{3,5})", r.stderr)
    if not m:
        raise RuntimeError("could not read the screen recording's size")
    return int(m.group(1)), int(m.group(2))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--robot-repo", type=Path, required=True, help="a THROWAWAY robot repo clone")
    ap.add_argument("--adb", default="adb")
    ap.add_argument("--source-program", default="LogGamepad",
                    help="a Blocks program on the Hub that uses no hardware, copied as the demo")
    args = ap.parse_args()
    repo = args.robot_repo.expanduser().resolve()

    import imageio_ffmpeg
    from playwright.sync_api import expect, sync_playwright
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    out = TOOL_ROOT / "hub-backups" / f"e2e-{lh.make_timestamp()}"
    run = Run(args, out)

    outcome, detail = lh.adb_connect(args.adb, TARGET, 60)
    if outcome != "ok":
        print(f"Cannot reach the Hub with adb: {detail}")
        return 1
    if any(n.startswith("ZZTest_") for n in run.hub_names()):
        print("ZZTest_ files are already on the Hub. Run hub_smoke.py --cleanup-only first.")
        return 1

    # The demo program: a copy of a gamepad-only program, so saving shows no hardware warnings.
    for suffix in (".blk", ".js"):
        run.hub_write(f"{DEMO}{suffix}", run.hub_read(f"{args.source_program}{suffix}"))

    token = secrets.token_hex(16)
    cfg = lh.build_config({
        "helper_token": token,
        "code_repo_path": str(repo),
        "backups_dir": tempfile.mkdtemp(prefix="ftc-e2e-backups-"),
        "adb_path": args.adb,
    })
    helper_log = open(out / "helper.log", "w", encoding="utf-8")
    helper = lh.Helper(cfg, log=lambda m: (helper_log.write(m + "\n"), helper_log.flush()))
    srv = lh.make_server(helper, port=HELPER_PORT)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    profile = Path(tempfile.mkdtemp(prefix="ftc-e2e-profile-"))
    restored_prefix = {"value": ""}
    first_sync = {"hash": ""}
    screen = out / "screen.mp4"
    recorder = None
    bounds = None

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(profile), channel="chromium", headless=False, viewport=None,
            args=[f"--disable-extensions-except={EXT_DIR}", f"--load-extension={EXT_DIR}",
                  "--window-position=40,60", "--window-size=900,600", "--no-first-run",
                  "--no-default-browser-check", "--hide-crash-restore-bubble"],
        )
        # The first window holds a hidden driver page: find the extension, pin it, then
        # open the Hub in its own big window.
        driver = ctx.pages[0] if ctx.pages else ctx.new_page()
        driver.goto("chrome://extensions")
        ext_id = driver.evaluate(
            """async () => {
                for (let i = 0; i < 50; i++) {
                    const info = await new Promise(r => chrome.developerPrivate.getExtensionsInfo({includeDisabled: true}, r));
                    if (info.length) {
                        await new Promise(r => chrome.developerPrivate.updateExtensionConfiguration(
                            {extensionId: info[0].id, pinnedToToolbar: true}, r));
                        return info[0].id;
                    }
                    await new Promise(r => setTimeout(r, 100));
                }
                return null;
            }""")
        if not ext_id:
            raise RuntimeError("the extension did not load")
        driver.goto(f"chrome-extension://{ext_id}/manifest.json")
        with ctx.expect_page() as new_page:
            hub_window = driver.evaluate(
                """w => new Promise(r => chrome.windows.create(
                    {url: w.url, left: w.left, top: w.top, width: w.width, height: w.height, focused: true},
                    win => r(win.id)))""",
                dict(WINDOW, url=HUB))
        run.hub = new_page.value
        def on_dialog(d):
            # "Leave site?" when navigating away from the editor: leave. Anything else: dismiss.
            print(f"  ({d.type} dialog: {d.message!r})")
            d.accept() if d.type == "beforeunload" else d.dismiss()
        run.hub.on("dialog", on_dialog)
        run.hub.wait_for_load_state()
        driver.evaluate("() => chrome.windows.getCurrent(w => chrome.windows.update(w.id, {state: 'minimized'}))")
        run.pause(1.0)
        # Chrome may shrink the window to fit the screen, so ask it for the real bounds.
        bounds = driver.evaluate(
            "wid => new Promise(r => chrome.windows.get(wid, w => r({x: w.left, y: w.top, w: w.width, h: w.height})))",
            hub_window)
        bounds["sw"] = run.hub.evaluate("() => screen.width")
        pop = Popup(driver, hub_window)

        recorder = start_screen_recording(ffmpeg, screen)
        run.t0 = time.time()
        run.caption("FTC Control Hub Sync: the browser extension on a real Control Hub")
        run.pause(3)

        def editor_frame(program: str):
            deadline = time.time() + 90  # the Hub compiles its stylesheets before loading the editor
            while time.time() < deadline:
                for f in run.hub.frames:
                    if f.url.startswith(f"{HUB}/FtcBlocks.html") and f"project={program}" in f.url:
                        f.wait_for_function("() => window.blocksFinishedLoading === true", timeout=60000)
                        return f
                run.pause(0.3)
            raise RuntimeError(f"Blocks editor for {program} did not load")

        def open_program(program: str):
            run.hub.goto(hub_page_url(f"FtcBlocks.html?project={program}"), wait_until="commit")
            f = editor_frame(program)
            run.caption()
            return f

        state = {}
        try:
            # 1 ----------------------------------------------------------------
            def s1():
                pop.open()
                if not pop._call("open", "#settingsDrawer"):
                    pop.click("#settingsDrawer summary")
                run.pause(0.8)
                pop.type("#tokenInput", token)
                run.pause(0.8)
                pop.click("#settingsDrawer summary")
                pop.text_is("#helperBadge", "Online", 10)
                pop.text_is("#hubBadge", "Reachable", 10)
                pop.visible("#tokenWarning", False, 5)
                run.pause(1.5)
                return "Helper: Online, Hub: Reachable, token accepted"
            run.step("1. Click the extension: helper online, real Hub reachable", s1)

            # 2 ----------------------------------------------------------------
            def s2():
                state["frame"] = open_program(DEMO)
                pop.open()
                pop.text_is("#scopeText", f"Will back up: {DEMO} (Blocks) + all Java", 15)
                pop.text_is("#blocksStatus", f"{DEMO}: not backed up yet", 30)
                pop.text_has("#javaStatus", "All Java:", 5)
                run.pause(2)
                return (f"popup: '{pop.text('#scopeText')}' / '{pop.text('#blocksStatus')}' / "
                        f"'{pop.text('#javaStatus')}'")
            run.step(f"2. Open {DEMO} in the Hub's Blocks editor: the popup names it", s2)

            # 3 ----------------------------------------------------------------
            def s3():
                if pop.is_open():
                    pop._call("close")
                f = state["frame"]
                block = run.hub.frame_locator("#theIFrame").locator("g.blocklyDraggable").first
                box = block.bounding_box()
                if box:
                    x, y = box["x"] + 15, box["y"] + 12
                    run.hub.mouse.move(x, y)
                    run.hub.mouse.down()
                    run.hub.mouse.move(x + 120, y + 70, steps=25)
                    run.hub.mouse.up()
                label = run.hub.frame_locator("#theIFrame").locator("#ftcSyncNotSaved")
                try:
                    expect(label).to_be_visible(timeout=4000)
                except AssertionError:  # the drag missed: move a block through Blockly instead
                    f.evaluate("() => workspace.getTopBlocks(false)[0].moveBy(120, 70)")
                    expect(label).to_be_visible(timeout=6000)
                run.pause(2)
                pop.open()
                pop.visible("#unsavedWarning", True, 10)
                pop.text_has("#unsavedWarning", f'"{DEMO}" has changes', 5)
                run.pause(2)
                return "'Not saved' label beside Save OpMode; popup shows the warning"
            run.step("3. Move a block without saving: 'Not saved' in the editor, warning in the popup", s3)

            # 4 ----------------------------------------------------------------
            def s4():
                pop.ensure_open()
                pop.type("#noteInput", "Demo sync with an unsaved change")
                pop.wait("enabled", "#syncBtn", lambda v: v is True, 5, "Sync enabled")
                run.pause(0.8)
                pop.click("#syncBtn")
                pop.text_has("#logConsole", "Sync complete at", 90)
                pop.show("#logConsole")
                pop.text_has("#logConsole", "unsaved changes in the Blocks editor", 5)
                subject = git(repo, "log", "-1", "--format=%s")
                assert subject == f"{DEMO}: Demo sync with an unsaved change - tested on bot", subject
                changed = git(repo, "show", "--name-only", "--format=", "HEAD").splitlines()
                blocks = sorted(c for c in changed if c.startswith("blocks/"))
                assert blocks == [f"blocks/{DEMO}.blk", f"blocks/{DEMO}.js"], blocks
                first_sync["hash"] = git(repo, "rev-parse", "--short", "HEAD")
                run.pause(2)
                pop.show("#scopeBox")
                pop.text_has("#blocksStatus", f"{DEMO}: same as backup from", 30)
                run.pause(2)
                return f"commit '{subject}'; Blocks files in it: {', '.join(blocks)}"
            run.step("4. Sync anyway: it warns, and backs up only the open program + all Java", s4)

            # 5 ----------------------------------------------------------------
            def s5():
                if pop.is_open():
                    pop._call("close")
                run.hub.frame_locator("#theIFrame").get_by_role("button", name="Save OpMode").click()
                label = run.hub.frame_locator("#theIFrame").locator("#ftcSyncNotSaved")
                expect(label).to_be_hidden(timeout=10000)
                run.pause(2)
                pop.open()
                pop.visible("#unsavedWarning", False, 10)
                pop.text_has("#blocksStatus", f"{DEMO}: changed since backup from", 30)
                run.pause(2)
                return f"label gone; popup: '{pop.text('#blocksStatus')}'"
            run.step("5. Click Save OpMode: the warning clears; popup says 'changed since backup'", s5)

            # 6 ----------------------------------------------------------------
            def s6():
                pop.ensure_open()
                pop.type("#noteInput", "Demo sync after saving")
                run.pause(0.8)
                pop.click("#syncBtn")
                pop.text_has("#logConsole", "Demo sync after saving - tested on bot (", 90)
                subject = git(repo, "log", "-1", "--format=%s")
                assert subject == f"{DEMO}: Demo sync after saving - tested on bot", subject
                pop.show("#logConsole")
                run.pause(1.5)
                pop.show("#scopeBox")
                pop.text_has("#blocksStatus", f"{DEMO}: same as backup from", 30)
                run.pause(2)
                return f"commit '{subject}'; popup: '{pop.text('#blocksStatus')}'"
            run.step("6. Sync the saved program: popup says 'same as backup'", s6)

            # 7 ----------------------------------------------------------------
            def s7():
                pop.open()
                pop.click("#restoreDrawer summary")
                pop.wait("count", f"#commitSelect option[value='{first_sync['hash']}']",
                         lambda v: v == 1, 15, "versions to load")
                pop.show("#restoreDrawer")
                label = pop.driver.evaluate(
                    """h => chrome.extension.getViews({type: 'popup'})[0].document
                        .querySelector(`#commitSelect option[value='${h}']`).textContent""", first_sync["hash"])
                assert re.match(r"^\w{3}, \w{3} \d{1,2}, \d{1,2}:\d{2}\s?[AP]M - ", label), label
                run.pause(1.5)
                pop.select("#commitSelect", first_sync["hash"])
                box = f"#fileList input[value='blocks/{DEMO}.blk']"
                pop.wait("count", box, lambda v: v == 1, 15, "files to load")
                run.pause(1)
                pop.check(box)
                prefix = pop.value("#restorePrefixInput")
                assert re.match(r"^[A-Z][a-z]{2}\d{1,2}_\d{3,4}[ap]m$", prefix), prefix
                restored_prefix["value"] = prefix
                pop.show("#restoreBtn")
                run.pause(1.5)
                pop.click("#restoreBtn")
                pop.text_has("#restoreConfirmText", prefix, 5)
                pop.show("#restoreConfirm")
                run.pause(2)
                pop.click("#restoreConfirmBtn")
                pop.text_has("#logConsole", "Restored 2 files", 90)
                pop.show("#logConsole")
                names = run.hub_names()
                for suffix in (".blk", ".js"):
                    assert f"{prefix}_{DEMO}{suffix}" in names, names
                run.pause(2)
                return f"version '{label}' restored as {prefix}_{DEMO}.blk + .js"
            run.step("7. Restore the older version: versions listed by date, new name is the date", s7)

            # 8 ----------------------------------------------------------------
            def s8():
                if pop.is_open():
                    pop._call("close")
                name = f"{restored_prefix['value']}_{DEMO}"
                f = open_program(name)
                n_blocks = f.evaluate("() => workspace.getAllBlocks(false).length")
                assert n_blocks > 0, "no blocks"
                on_hub = f.evaluate("() => savedBlkFileContent")
                backed_up = subprocess.run(["git", "show", f"{first_sync['hash']}:blocks/{DEMO}.blk"],
                                           cwd=repo, capture_output=True, text=True).stdout
                assert on_hub == backed_up, "restored blocks differ from the backed-up version"
                run.pause(2.5)
                pop.open()
                pop.text_is("#scopeText", f"Will back up: {name} (Blocks) + all Java", 15)
                run.pause(2)
                return f"{name} opens with {n_blocks} blocks, identical to the version from step 4"
            run.step("8. The restored copy opens in the Blocks editor with the old blocks", s8)

            # 9 ----------------------------------------------------------------
            def restore_again(keep_names: bool, files_from: str):
                pop.ensure_open()
                if not pop._call("open", "#restoreDrawer"):
                    pop.click("#restoreDrawer summary")
                pop.wait("count", f"#commitSelect option[value='{files_from}']", lambda v: v == 1, 15, "versions")
                pop.select("#commitSelect", files_from)
                box = f"#fileList input[value='blocks/{DEMO}.blk']"
                pop.wait("count", box, lambda v: v == 1, 15, "files to load")
                pop.check(box)
                if keep_names:
                    pop.check("#keepNamesCheck")
                    pop.text_is("#restoreBtnLabel", "Restore to Hub With Original Names", 5)
                pop.show("#restoreBtn")
                run.pause(1.5)
                pop.click("#restoreBtn")
                pop.show("#restoreConfirm")
                run.pause(2)
                pop.click("#restoreConfirmBtn")

            def s9():
                restore_again(False, first_sync["hash"])
                pop.text_has("#logConsole", "already exist on the Hub", 60)
                pop.show("#logConsole")
                run.pause(2)
                return "refused: those names are already on the Hub; nothing changed"
            run.step("9. Restore the same again: refused, nothing is overwritten", s9)

            # 10 ---------------------------------------------------------------
            def s10():
                before = run.hub_read(f"{DEMO}.blk")
                pop.open()
                restore_again(True, first_sync["hash"])
                pop.text_has("#logConsole", "never replaces a program", 60)
                pop.show("#logConsole")
                assert run.hub_read(f"{DEMO}.blk") == before, "the program on the Hub changed"
                run.pause(2)
                return f"refused: {DEMO} is on the Hub, and its file is unchanged"
            run.step("10. 'Keep original names' while the program exists: refused", s10)

            # 11 ---------------------------------------------------------------
            def s11():
                for suffix in (".blk", ".js"):
                    run.hub_remove(f"{DEMO}{suffix}")
                assert f"{DEMO}.blk" not in run.hub_names()
                run.caption(f"11. {DEMO} deleted from the Hub (like a new Hub): restore it with its original name")
                run.pause(2)
                pop.open()
                restore_again(True, git(repo, "rev-parse", "--short", "HEAD"))
                pop.text_has("#logConsole", f"Restored 2 files: {DEMO}.blk, {DEMO}.js", 60)
                pop.show("#logConsole")
                backed_up = subprocess.run(["git", "show", f"HEAD:blocks/{DEMO}.blk"], cwd=repo,
                                           capture_output=True).stdout
                assert run.hub_read(f"{DEMO}.blk") == backed_up, "restored file differs from the backup"
                run.pause(2)
                return f"{DEMO}.blk and .js back under their own names, identical to the latest backup"
            run.step("11. New-Hub setup: restore with original names onto an empty spot", s11)

            # 12 ---------------------------------------------------------------
            def s12():
                if pop.is_open():
                    pop._call("close")
                try:
                    run.hub.goto(hub_page_url("java/editor.html"), wait_until="commit")
                except Exception as e:  # the Hub page rewrites its own address while loading
                    if "ERR_ABORTED" not in str(e):
                        raise
                run.caption()
                run.pause(2.5)
                pop.open()
                pop.text_has("#scopeText", "Will back up: all Java", 15)
                run.pause(2.5)
                return f"popup: '{pop.text('#scopeText')}'"
            run.step("12. In OnBot Java (no Blocks program open): Sync would back up all Java only", s12)
        finally:
            # clean up -----------------------------------------------------------
            def cleanup():
                if pop.is_open():
                    pop._call("close")
                leftovers = [n for n in run.hub_names() if DEMO in n]
                for n in leftovers:
                    run.hub_remove(n)
                remain = [n for n in run.hub_names() if DEMO in n]
                assert not remain, remain
                return "removed " + ", ".join(leftovers)
            run.step("13. Clean up: delete every demo file from the Hub", cleanup)
            run.caption("Done. Press Refresh Projects on the Hub's Blocks page to forget the demo files.")
            run.pause(3)
            if recorder:
                stop_screen_recording(recorder)
            ctx.close()

    srv.shutdown()
    helper_log.close()

    # Crop the screen recording to the browser window.
    final = out / "e2e.mp4"
    try:
        vw, vh = video_size(ffmpeg, screen)
        scale = vw / bounds["sw"]
        x, y = int(bounds["x"] * scale), int(bounds["y"] * scale)
        w = min(int(bounds["w"] * scale), vw - x) // 2 * 2
        h = min(int(bounds["h"] * scale), vh - y) // 2 * 2
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(screen),
                        "-vf", f"crop={w}:{h}:{x}:{y},scale=1440:-2", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-crf", "23", str(final)], check=True)
    except Exception as e:
        print(f"Could not crop the recording ({e}); see {screen}")
        final = screen

    passed = sum(s["ok"] for s in run.steps)
    lines = [f"# Real-Hub extension run, {datetime.now():%a %b %d %Y %I:%M %p}", "",
             f"{passed} of {len(run.steps)} steps passed. Video: `{final.name}` "
             "(the browser window; the extension popup opens from the toolbar in each step).", "",
             "| Step | Result | Video time | What was checked |", "| --- | --- | --- | --- |"]
    for s in run.steps:
        mm, ss = divmod(int(s["at"]), 60)
        detail = s["detail"].replace("|", "/")
        lines.append(f"| {s['title']} | {'PASS' if s['ok'] else 'FAIL'} | {mm}:{ss:02d} | {detail} |")
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "report.json").write_text(json.dumps(run.steps, indent=2), encoding="utf-8")
    print(f"\n{passed} of {len(run.steps)} steps passed")
    print(f"Video:  {final}")
    print(f"Report: {out / 'report.md'}")
    return 0 if passed == len(run.steps) else 1


if __name__ == "__main__":
    sys.exit(main())
