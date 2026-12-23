#!/usr/bin/env python3
"""Records the student tutorial video on a real Control Hub.

One realistic program, MecanumTeleOp (gamepad driving on the motors frontLeft, frontRight,
backLeft and backRight), carries the whole story, from the simplest use to the most
common ones:

  1. Your first backup
  2. Change something (and forget to save)
  3. Get an old version back
  4. OnBot Java
  5. Tips for power users (including more than one robot)

The video gets a title band on top and running commentary just under it. Run it on a Mac on
the Hub's Wi-Fi, with nothing covering the browser window (about 6 minutes):

    python3 scripts/tutorial_video.py

Needs what hub_e2e_video.py needs. The active robot configuration must have motors named
frontLeft, frontRight, backLeft and backRight (or pass --check-hardware no to skip).

The Hub must not already have MecanumTeleOp. The script puts it there, plus the
restored copy the tutorial makes, and deletes both at the end. Your other programs are
only read. Backups go to a new, empty robot repo in a temporary folder, so the story
starts from "never backed up" every time. Push to GitHub and Switch Wi-Fi are on, as after
setup: each backup hops to INTERNET_SSID, pushes to GITHUB_REPO and comes back to HUB_SSID.
GITHUB_REPO must be a THROWAWAY repo: each run force-pushes a fresh start over it.
A Mac switches Wi-Fi only with the passwords: put them in demo-wifi.local.json (ignored by
Git) as {"<HUB_SSID>": "...", "<INTERNET_SSID>": "..."}. They are never printed.

Output, in hub-backups/tutorial-<time>/ (ignored by Git): tutorial.mp4, captions.ass,
screen.mp4 (the raw recording) and helper.log.
"""
from __future__ import annotations

import argparse
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import local_helper as lh  # noqa: E402
import video_kit as vk  # noqa: E402

TOOL_ROOT = HERE.parent
EXT_DIR = TOOL_ROOT / "extension"
HUB = "http://192.168.43.1:8080"
TARGET = "192.168.43.1:5555"
BLOCKS = "/sdcard/FIRST/blocks"
PROGRAM = "MecanumTeleOp"
HELPER_PORT = 47821
HUB_SSID = "17346-CH-G"      # the Hub's Wi-Fi
INTERNET_SSID = "Blownie Extra"      # the Wi-Fi backups hop to for GitHub
GITHUB_REPO = "https://github.com/abhinavrau/zz-throwaway-robot.git"  # a throwaway, reset each run
WIFI_PASSWORDS = TOOL_ROOT / "demo-wifi.local.json"
WINDOW = {"left": 0, "top": 30, "width": 1440, "height": 860}
BLOCKS_LIST = f"{HUB}/?page=FtcBlocksProjects.html&pop=true"
STAND_IN_JS = "// Replaced by the Blocks editor on Save.\n"


# ---------------------------------------------------------------- the example program

def _num(n: str, block_id: str = "") -> str:
    bid = f' id="{block_id}"' if block_id else ""
    return f'<block type="math_number"{bid}><field name="NUM">{n}</field></block>'


def _shadow(n: str = "1") -> str:
    return f'<shadow type="math_number"><field name="NUM">{n}</field></shadow>'


def _get(var: str) -> str:
    return f'<block type="variables_get"><field name="VAR" id="v_{var}">{var}</field></block>'


def _arith(op: str, a: str, b: str) -> str:
    return (f'<block type="math_arithmetic"><field name="OP">{op}</field>'
            f'<value name="A">{_shadow()}{a}</value><value name="B">{_shadow()}{b}</value></block>')


def _stick(prop: str) -> str:
    return (f'<block type="gamepad_getProperty_Number"><field name="IDENTIFIER">gamepad1</field>'
            f'<field name="PROP">{prop}</field><data>{{"IDENTIFIER":"gamepad1"}}</data></block>')


def _set(var: str, value: str, nxt: str = "") -> str:
    return (f'<block type="variables_set"><field name="VAR" id="v_{var}">{var}</field>'
            f'<value name="VALUE">{value}</value>{_next(nxt)}</block>')


def _next(nxt: str) -> str:
    return f"<next>{nxt}</next>" if nxt else ""


def _comment(text: str, nxt: str = "") -> str:
    return f'<block type="comment"><field name="COMMENT">{text}</field>{_next(nxt)}</block>'


def _direction(motor: str, nxt: str = "") -> str:
    return (f'<block type="dcMotor_setProperty_Direction"><field name="IDENTIFIER">{motor}AsDcMotor</field>'
            f'<field name="PROP">Direction</field><data>{{"IDENTIFIER":"{motor}"}}</data>'
            f'<value name="VALUE"><shadow type="dcMotor_typedEnum_direction">'
            f'<field name="DIRECTION">REVERSE</field></shadow></value>{_next(nxt)}</block>')


def _power(left: str, right: str, nxt: str = "") -> str:
    return (f'<block type="dcMotor_setDualProperty"><field name="PROP">Power</field>'
            f'<field name="IDENTIFIER1">{left}AsDcMotor</field><field name="IDENTIFIER2">{right}AsDcMotor</field>'
            f'<data>{{"IDENTIFIER1":"{left}","IDENTIFIER2":"{right}"}}</data>'
            f'<value name="VALUE1">{_shadow()}{_arith("ADD", _get("drive"), _get("turn"))}</value>'
            f'<value name="VALUE2">{_shadow()}{_arith("MINUS", _get("drive"), _get("turn"))}</value>'
            f'{_next(nxt)}</block>')


def _telemetry(key: str, value: str, nxt: str = "") -> str:
    return (f'<block type="telemetry_addTextData_All">'
            f'<value name="KEY"><shadow type="text"><field name="TEXT">{key}</field></shadow></value>'
            f'<value name="TEXT"><shadow type="text"><field name="TEXT">text</field></shadow>{value}</value>'
            f'{_next(nxt)}</block>')


def _update(nxt: str = "") -> str:
    return f'<block type="telemetry_update">{_next(nxt)}</block>'


def program_blk(speed: str = "0.8") -> str:
    loop = _set("drive", _arith("MULTIPLY", (
        '<block type="math_single"><field name="OP">NEG</field>'
        f'<value name="NUM">{_shadow("9")}{_stick("LeftStickY")}</value></block>'), _get("speed")),
        _set("turn", _arith("MULTIPLY", _stick("RightStickX"), _get("speed")),
             _power("frontLeft", "frontRight",
                    _power("backLeft", "backRight",
                           _telemetry("Speed", _get("speed"), _update())))))
    body = _direction("frontLeft", _direction("backLeft",
        _telemetry("Status", '<block type="text"><field name="TEXT">Ready to drive</field></block>', _update(
            '<block type="linearOpMode_waitForStart">' + _next(
                _comment("Driver speed: 1 is full speed",
                         _set("speed", _num(speed, "speedNumber"),
                              '<block type="controls_whileUntil"><field name="MODE">WHILE</field>'
                              '<value name="BOOL"><block type="linearOpMode_opModeIsActive"/></value>'
                              f'<statement name="DO">{loop}</statement></block>'))) + "</block>"))))
    return ('<xml xmlns="https://developers.google.com/blockly/xml">'
            '<variables><variable id="v_speed">speed</variable><variable id="v_drive">drive</variable>'
            '<variable id="v_turn">turn</variable></variables>'
            '<block type="procedures_defnoreturn" id="runOpMode" deletable="false" x="40" y="30">'
            '<field name="NAME">runOpMode</field>'
            f'<statement name="STACK">{body}</statement></block></xml>'
            "<?xml version='1.0' encoding='UTF-8' standalone='yes' ?>"
            '<Extra><OpModeMeta flavor="TELEOP" group="" /><Enabled value="true" /></Extra>')


# ---------------------------------------------------------------- the Hub over adb

class Hub:
    def __init__(self, adb: str):
        self.adb_path = adb

    def adb(self, *args: str):
        return lh.run_cmd([self.adb_path, "-s", TARGET, *args], timeout=60)

    def names(self) -> list[str]:
        rc, out, err = self.adb("shell", "ls", "-1", BLOCKS)
        if rc != 0:
            raise RuntimeError(f"ls {BLOCKS} failed: {err}")
        return [n.strip() for n in out.splitlines() if n.strip()]

    def write(self, name: str, data: str) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / name
            local.write_text(data, encoding="utf-8")
            rc, out, err = self.adb("push", str(local), f"{BLOCKS}/{name}")
            if rc != 0:
                raise RuntimeError(f"push {name} failed: {out} {err}")

    def size(self, name: str) -> int:
        rc, out, _ = self.adb("shell", "stat", "-c", "%s", f"'{BLOCKS}/{name}'")
        return int(out.strip()) if rc == 0 and out.strip().isdigit() else -1

    def remove(self, name: str) -> None:
        self.adb("shell", "rm", "-f", f"'{BLOCKS}/{name}'")


# ---------------------------------------------------------------- the recording

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--adb", default="adb")
    ap.add_argument("--check-hardware", default="yes", choices=["yes", "no"])
    args = ap.parse_args()
    import json
    try:
        passwords = json.loads(WIFI_PASSWORDS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        passwords = {}
    missing = [s for s in (HUB_SSID, INTERNET_SSID) if not passwords.get(s)]
    if sys.platform == "darwin" and missing:
        print(f"Put the Wi-Fi passwords for {', '.join(missing)} in {WIFI_PASSWORDS} first "
              '(like {"' + HUB_SSID + '": "...", "' + INTERNET_SSID + '": "..."}).')
        return 1
    # A new robot repo for each recording: the first backup is really the first.
    repo = Path(tempfile.mkdtemp(prefix="ftc-tutorial-")) / "team-robot-code"
    repo.mkdir()
    for cmd in (["init", "-q", "-b", "main"], ["config", "user.name", "Maya Lee"],
                ["config", "user.email", "maya@example.com"],
                ["commit", "-q", "--allow-empty", "-m", "Start of the season"],
                ["remote", "add", "origin", GITHUB_REPO],
                ["push", "-q", "--force", "-u", "origin", "main"]):
        subprocess.run(["git", *cmd], cwd=repo, check=True)

    import imageio_ffmpeg
    from playwright.sync_api import expect, sync_playwright
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    vk.require_unlocked_screen()
    out = TOOL_ROOT / "hub-backups" / f"tutorial-{lh.make_timestamp()}"
    out.mkdir(parents=True)
    hub = Hub(args.adb)
    outcome, detail = lh.adb_connect(args.adb, TARGET, 60)
    if outcome != "ok":
        print(f"Cannot reach the Hub with adb: {detail}")
        return 1
    clash = [n for n in hub.names() if n.startswith(f"{PROGRAM}.") or n.endswith(f"_{PROGRAM}.blk")]
    if clash:
        print(f"The Hub already has {', '.join(clash)}. Rename or remove them first.")
        return 1
    made: list[str] = []  # every file this run creates on the Hub, deleted at the end

    token = secrets.token_hex(16)
    cfg = lh.build_config({
        "helper_token": token,
        "code_repo_path": str(repo),
        "backups_dir": tempfile.mkdtemp(prefix="ftc-tutorial-backups-"),
        "adb_path": args.adb,
        "hub_ssid": HUB_SSID,
        "internet_ssid": INTERNET_SSID,
        "auto_wifi": True,
        "auto_push": True,
        "wifi_passwords": {s: passwords[s] for s in (HUB_SSID, INTERNET_SSID) if passwords.get(s)},
    })
    helper_log = open(out / "helper.log", "w", encoding="utf-8")
    helper = lh.Helper(cfg, log=lambda m: (helper_log.write(m + "\n"), helper_log.flush()))
    srv = lh.make_server(helper, port=HELPER_PORT)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    profile = Path(tempfile.mkdtemp(prefix="ftc-tutorial-profile-"))
    failed = None
    studio = None
    bounds = None
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(profile), channel="chromium", headless=False, no_viewport=True, color_scheme="light",
            args=[f"--disable-extensions-except={EXT_DIR}", f"--load-extension={EXT_DIR}",
                  "--window-position=40,60", "--window-size=900,600", "--no-first-run",
                  "--no-default-browser-check", "--hide-crash-restore-bubble"],
        )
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
        # Set up as the setup video leaves it: token, Wi-Fi names, push and switching on.
        driver.evaluate("""s => chrome.storage.local.set({helperToken: s.token, hubSsid: s.hub,
            internetSsid: s.net, autoWifi: true, pushChecked: true, setupOpened: true})""",
                        {"token": token, "hub": HUB_SSID, "net": INTERNET_SSID})
        with ctx.expect_page() as new_page:
            hub_window = driver.evaluate(
                """w => new Promise(r => chrome.windows.create(
                    {url: w.url, left: w.left, top: w.top, width: w.width, height: w.height, focused: true},
                    win => r(win.id)))""",
                dict(WINDOW, url="about:blank"))
        page = new_page.value
        page.on("dialog", lambda d: d.accept() if d.type == "beforeunload" else d.dismiss())

        def pause(seconds: float) -> None:
            page.wait_for_timeout(seconds * 1000)

        pointer = vk.Pointer(page, pause)
        pop = vk.Popup(driver, hub_window, highlight=True, pause=pause)
        studio = vk.Studio(ffmpeg, out, pause)
        say, title = studio.say, studio.title
        editor = page.frame_locator("#theIFrame")

        def frame_for(fragment: str, ready_js: str, timeout: float = 90):
            deadline = time.time() + timeout
            while time.time() < deadline:
                for f in page.frames:
                    if f != page.main_frame and fragment in f.url:
                        try:
                            if f.evaluate(ready_js):
                                return f
                        except Exception:
                            pass
                pause(0.3)
            raise RuntimeError(f"{fragment} did not load")

        def editor_ready(program: str):
            f = frame_for(f"FtcBlocks.html?project={program}", "() => window.blocksFinishedLoading === true")
            pointer.show()
            return f

        def blocks_list():
            return frame_for("FtcBlocksProjects.html", "() => document.querySelectorAll('.project_name').length > 0")

        def nav(name: str):
            pointer.click(page.get_by_text(name, exact=True).first)

        def open_from_list(program: str):
            blocks_list()
            row = editor.locator(".project_name", has_text=program).first
            expect(row).to_be_visible(timeout=15000)
            pointer.click(row, dx=0.1)
            return editor_ready(program)

        def speed_field():
            f = editor_ready_frame["f"]
            f.evaluate("""() => workspace.getBlockById('speedNumber').getSvgRoot()
                .setAttribute('data-tut', 'speed')""")
            return editor.locator("g[data-tut='speed'] .blocklyEditableText").first

        editor_ready_frame = {}

        try:
            # ---- off camera: put MecanumTeleOp on the Hub and save it once, so the
            # Hub also generates MecanumTeleOp.js, the file the robot runs.
            # The Hub lists a program only when both files exist; Save replaces the stand-in .js.
            made.extend([f"{PROGRAM}.blk", f"{PROGRAM}.js"])
            hub.write(f"{PROGRAM}.blk", program_blk("0.8"))
            hub.write(f"{PROGRAM}.js", STAND_IN_JS)
            page.goto(f"{HUB}/?page=FtcBlocks.html?project={PROGRAM}&pop=true", wait_until="commit")
            f = editor_ready(PROGRAM)
            n_blocks = f.evaluate("() => workspace.getAllBlocks(false).length")
            missing = f.evaluate("() => missingHardwareNames")
            print(f"{PROGRAM}: {n_blocks} blocks, missing hardware: {missing}")
            if n_blocks < 20:
                raise RuntimeError(f"{PROGRAM} did not load properly ({n_blocks} blocks)")
            if missing and args.check_hardware == "yes":
                raise RuntimeError(f"the active configuration has no {missing}; pick the Mecanum one")
            f.evaluate("() => workspace.scrollbar && workspace.scroll(0, 0)")
            editor.get_by_role("button", name="Save OpMode").click()
            expect(editor.locator("#ftcSyncNotSaved")).to_be_hidden(timeout=10000)
            for _ in range(20):
                if hub.size(f"{PROGRAM}.js") > len(STAND_IN_JS):
                    break
                pause(0.5)
            else:
                raise RuntimeError("saving did not generate MecanumTeleOp.js")
            page.goto(BLOCKS_LIST, wait_until="commit")
            blocks_list()
            driver.evaluate("() => chrome.windows.getCurrent(w => chrome.windows.update(w.id, {state: 'minimized'}))")
            vk.fit_window(driver, hub_window, page)
            vk.bring_to_front(page)
            pause(1.5)
            bounds = vk.window_bounds(driver, hub_window, page)
            pointer.show()

            # ---- on camera -----------------------------------------------------------
            studio.start()
            title("Salsanator: how to use it")
            pause(0.5)
            say("This tool saves copies of your robot code from the Control Hub, "
                "so you can always get back a version that worked.")
            say("We'll use one program the whole way through: MecanumTeleOp, "
                "which drives a mecanum robot with gamepad 1.")

            # 1 ---------------------------------------------------------------------
            title("Part 1 of 5 · Your first backup")
            say("Open your program from the Blocks page, like you always do.", wait=False)
            pause(1.5)
            f = open_from_list(PROGRAM)
            editor_ready_frame["f"] = f
            say("Here it is. The speed block sets how fast the robot drives: 0.8 is 80% power.", wait=False)
            pointer.move_to(speed_field(), dx=0.95, dy=1.05)
            pause(studio_wait(studio))
            say("Now click the extension's icon in the toolbar.", wait=False)
            pause(1.2)
            pop.open()
            pop.text_is("#scopeText", f"Backing up: {PROGRAM} + all Java", 15)
            pop.text_has("#blocksStatus", "never backed up", 30)
            say(f"It already knows which program is open: {PROGRAM}, plus all your Java files. "
                "It has never been backed up.")
            pop.text_has("#connText", f"Connected to {HUB_SSID}", 15)
            say("The top says which robot you're on. It's named after its Control Hub.", wait=False)
            pop._call("flash", "#connStatus")
            pause(studio_wait(studio))
            say("Type what you changed, in a few words.", wait=False)
            pop.type("#noteInput", "Mecanum drive with gamepad 1", delay=0.06)
            pause(1.0)
            say("Then say how well it works. We drove it, so: Works on robot.", wait=False)
            pop.check("#statusChips input[value='tested on bot']")
            pause(1.5)
            say("Click Back Up.", wait=False)
            pause(0.8)
            pop.click("#syncBtn")
            pop.visible("#syncSteps", True, 30)
            pop.show("#syncSteps")
            say("It saves a copy on this laptop, then sends it to your team's GitHub. "
                "The robot's Wi-Fi has no internet, so the laptop hops to your internet Wi-Fi "
                "and back. You can watch each step.", wait=False)
            pop.text_has("#syncSteps", "Why does the Wi-Fi switch?", 30)
            pause(studio_wait(studio))
            say("The first time, it explains why. Click Got it.", wait=False)
            pause(1.5)
            pop.click("#syncSteps .steps-why button")
            pop.text_has("#resultMsg", "Also sent to GitHub", 120)
            pop.text_has("#blocksStatus", f"{PROGRAM}: backed up", 30)
            pop.show("#resultMsg")
            say("Done, and back on the robot's Wi-Fi. The green box says the copy is on this laptop "
                "and on GitHub.")
            pop.visible("#heatMeter", True, 10)
            pop.text_has("#heatMeter", "Ghost Pepper", 30)
            pop.show("#heatMeter")
            pop._call("flash", "#heatMeter")
            say("Three peppers: Ghost Pepper. Your code is on the robot, this laptop and GitHub. "
                "The safest it gets.", extra=0.3)

            # 2 ---------------------------------------------------------------------
            title("Part 2 of 5 · Change something (and forget to save)")
            pop.close()
            say("The drivers want gentler controls for practice. Let's change the speed to 0.5.",
                wait=False)
            pause(1.4)
            field = speed_field()
            pointer.click(field)
            inp = editor.locator(".blocklyHtmlInput")
            try:
                expect(inp).to_be_visible(timeout=4000)
                page.keyboard.press("Meta+A")
                page.keyboard.type("0.5", delay=180)
                pause(0.6)
                page.keyboard.press("Enter")
            except AssertionError:
                f.evaluate("() => workspace.getBlockById('speedNumber').setFieldValue('0.5', 'NUM')")
            value = f.evaluate("() => workspace.getBlockById('speedNumber').getFieldValue('NUM')")
            assert str(value) in ("0.5", ".5"), value
            not_saved = editor.locator("#ftcSyncNotSaved")
            expect(not_saved).to_be_visible(timeout=6000)
            pause(1.0)
            say("See the orange \"Not saved\" tag next to Save OpMode? "
                "The Hub still has the old version until you click Save.", wait=False)
            pointer.move_to(not_saved)
            pause(studio_wait(studio))
            say("Say you forget, and go to back up. The extension warns you.", wait=False)
            pause(1.0)
            pop.open()
            pop.visible("#unsavedWarning", True, 10)
            pause(studio_wait(studio))
            say("A backup now would miss your change. So close this, and click Save OpMode.",
                wait=False)
            pause(2.0)
            pop.close()
            pointer.click(editor.get_by_role("button", name="Save OpMode"))
            expect(not_saved).to_be_hidden(timeout=10000)
            pause(1.5)
            say("Saved. The tag is gone.", wait=False)
            pause(1.4)
            pop.open()
            pop.visible("#unsavedWarning", False, 10)
            pop.text_has("#blocksStatus", f"{PROGRAM}: changed since the backup", 30)
            say("The extension sees the change: it is newer than your last backup.")
            say("We haven't tried it on the robot yet, so pick Not tested yet.", wait=False)
            pop.type("#noteInput", "Slower drive speed for practice", delay=0.06)
            pause(0.8)
            pop.check("#statusChips input[value='compiles only']")
            pause(1.4)
            pop.click("#syncBtn")
            pop.visible("#syncSteps", True, 30)
            pop.show("#syncSteps")
            say("Back Up. Off to GitHub again, through the internet Wi-Fi.", wait=False)
            pop.text_has("#resultMsg", "Also sent to GitHub", 120)
            pop.text_has("#blocksStatus", f"{PROGRAM}: backed up", 30)
            pop.show("#resultMsg")
            say("Backed up again. Now there are two versions saved.", extra=0.5)

            # 3 ---------------------------------------------------------------------
            title("Part 3 of 5 · Get an old version back")
            say("At practice, 0.5 turns out too slow. Let's get the first version back.", wait=False)
            pause(1.5)
            say("Click the Get old code back tab.", wait=False)
            pause(1.0)
            pop.click("#tabRestore")
            pop.wait("count", "#commitSelect option", lambda v: v >= 3, 15, "backups to load")
            pause(studio_wait(studio) - 1)
            first = driver.evaluate(
                """() => { const s = chrome.extension.getViews({type: 'popup'})[0].document
                        .querySelector('#commitSelect');
                    const o = [...s.options].find(o => o.textContent.includes('Mecanum drive with gamepad 1'));
                    return o ? o.value : null; }""")
            assert first, "the first backup is not in the list"
            say("Each backup is listed by its date and time, who made it, and your note.", wait=False)
            pop.select("#commitSelect", first)
            box = f"#fileList input[value='blocks/{PROGRAM}.blk']"
            pop.wait("checked", box, lambda v: v is True, 15, "the open program to be ticked")
            pause(studio_wait(studio))
            say(f"Your open program, {PROGRAM}, is already ticked.")
            prefix = pop.value("#restorePrefixInput")
            copy_name = f"{prefix}_{PROGRAM}"
            made.extend([f"{copy_name}.blk", f"{copy_name}.js"])
            say("Restore as a copy puts it on the Hub under a new name. Your current program is not touched.",
                wait=False)
            pop.show("#restoreBtn")
            pop.click("#restoreBtn")
            pop.visible("#restoreConfirm", True, 5)
            pop.show("#restoreConfirm")
            pause(studio_wait(studio))
            pop.click("#restoreConfirmBtn")
            pop.text_has("#restoreHint", f"Restored: {copy_name}", 90)
            pop.show("#restoreHint")
            say(f"It's back, as {copy_name}: the date of the backup, then the program name.", extra=0.5)
            assert f"{copy_name}.blk" in hub.names()
            pop.close()
            say("Go to the Blocks page to find it.", wait=False)
            nav("Blocks")
            blocks_list()
            pause(1.5)
            f = open_from_list(copy_name)
            editor_ready_frame["f"] = f
            value = f.evaluate("() => workspace.getBlockById('speedNumber').getFieldValue('NUM')")
            assert str(value) == "0.8", value
            say("Open it: the speed is back to 0.8. You can drive with this one, "
                "or copy its blocks into your program.", wait=False)
            pointer.move_to(speed_field(), dx=0.95, dy=1.05)
            pause(studio_wait(studio) + 1.0)

            # 4 ---------------------------------------------------------------------
            title("Part 4 of 5 · OnBot Java")
            say("Writing Java in OnBot Java? It works the same way.", wait=False)
            pause(1.0)
            nav("OnBotJava")
            pause(3.5)
            pop.open()
            pop.text_has("#scopeText", "Backing up: all Java", 15)
            say("Every Java file is backed up each time, together with the open Blocks program, if there is one.")
            pop.type("#noteInput", "Checked the Java files", delay=0.06)
            pause(0.5)
            pop.click("#syncBtn")
            say("Nothing changed in Java since the last backup, so there is nothing new to save. That's fine.",
                wait=False)
            pop.text_has("#resultMsg", "Already backed up", 120)
            pop.show("#resultMsg")
            pause(studio_wait(studio))

            # 5 ---------------------------------------------------------------------
            title("Part 5 of 5 · Tips for power users")
            say("More options holds the settings you picked during setup.", wait=False)
            pop.click("#settingsDrawer summary")
            pop.show("#internetSsidInput")
            pause(studio_wait(studio))
            say("At a competition with no internet Wi-Fi? Untick Push to GitHub. "
                "Backups wait on this laptop and go up next time.", wait=False)
            pop._call("flash", "#pushCheck")
            pause(studio_wait(studio) + 0.5)
            say("New Wi-Fi at school? Change the names here.", wait=False)
            pop._call("flash", "#hubSsidInput")
            pop._call("flash", "#internetSsidInput")
            pause(studio_wait(studio) + 0.5)
            pop.show("#robotNameInput")
            say("More than one robot? Each one's code gets its own folder, and the top always says "
                "which robot you're on. Give this one a better name here.", wait=False)
            pop._call("flash", "#robotNameInput")
            pause(studio_wait(studio) + 0.5)
            pop.click("#settingsDrawer summary")
            pop.top()
            pop.click("#tabRestore")
            pause(1.0)
            pop.show("#getTeamBtn")
            say("Your team backs up from more than one laptop? Click Get latest changes from GitHub, "
                "and the list also shows the backups they pushed.", wait=False)
            pop._call("flash", "#getTeamBtn")
            pause(studio_wait(studio) + 0.5)
            pop.click("#restoreAdvanced summary")
            pop.show("#keepNamesCheck")
            say("Setting up a new or wiped Control Hub? On the Get old code back tab, under Advanced, "
                "tick Keep original names to put programs back exactly as they were.", wait=False)
            pop._call("flash", "#keepNamesCheck")
            pause(studio_wait(studio) + 0.5)
            pop.close()
            title("Back up often!")
            say("Back up after something works, before a big change, and before you leave the build room.")
            say("That's it. Happy coding!", extra=0.5)
        except Exception as e:
            failed = f"{type(e).__name__}: {e}"
            traceback.print_exc()
        finally:
            studio.stop()
            try:
                pop.close()
            except Exception:
                pass
            ctx.close()

    srv.shutdown()
    helper_log.close()

    # Delete everything this run put on the Hub.
    for name in made:
        hub.remove(name)
    left = [n for n in hub.names() if n in made]
    print("Removed from the Hub:", ", ".join(made) if not left else f"(still there: {left})")

    if bounds:
        final = studio.render(out / "tutorial.mp4", {"window": bounds})
        print(f"Video: {final}")
    if failed:
        print(f"FAILED: {failed}")
        return 1
    return 0


def studio_wait(studio: vk.Studio) -> float:
    """Reading time for the subtitle on screen now."""
    return vk.reading_time(studio.subs[-1][2]) if studio.subs else 2.0


if __name__ == "__main__":
    sys.exit(main())
