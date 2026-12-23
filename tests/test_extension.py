"""Layer 3: the browser extension, driven in Chromium by Playwright.

The popup page is opened as a normal tab at chrome-extension://<id>/popup.html,
talking to a real helper on 127.0.0.1:47821 (the port the manifest grants)
backed by FakeHub. Skips when Playwright is not installed, or when something
else (a real helper) already holds port 47821.

Install: python -m pip install playwright && python -m playwright install chromium
"""
from __future__ import annotations

import json
import os
import re
import socket
import sys
import threading
import time
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

import local_helper as lh  # noqa: E402
from conftest import ROBOT, TEAMCODE, TOKEN, git  # noqa: E402
from fakehub import FAKE_SERIAL  # noqa: E402

EXT_DIR = Path(__file__).resolve().parent.parent / "extension"
HELPER_PORT = 47821

OPMODE = """package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.eventloop.opmode.Autonomous;
import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode;

@Autonomous(name = "Auto Blue")
public class AutoBlue extends LinearOpMode {
    @Override
    public void runOpMode() {}
}
"""


def _port_listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


# ---- fixtures -------------------------------------------------------------------------

@pytest.fixture
def helper_on_47821(make_config):
    """Start the helper on the fixed port. Returns a callable so tests can pick overrides."""
    servers = []

    def start(**overrides):
        cfg = lh.build_config(make_config(**overrides))
        helper = lh.Helper(cfg, log=lambda m: None)
        try:
            srv = lh.make_server(helper, port=HELPER_PORT)
        except OSError as e:
            pytest.skip(f"port {HELPER_PORT} is in use (is a real helper running?): {e}")
        t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        t.start()
        servers.append(srv)
        return helper

    yield start
    for srv in servers:
        srv.shutdown()
        srv.server_close()


@pytest.fixture(scope="module")
def playwright_instance():
    with sync_api.sync_playwright() as p:
        yield p


@pytest.fixture
def browser(playwright_instance, tmp_path):
    kwargs = {}
    exe = os.environ.get("FTC_CHROMIUM_PATH")
    if exe:
        kwargs["executable_path"] = exe
    else:
        kwargs["channel"] = "chromium"  # full Chromium in new headless mode: loads extensions
    if os.environ.get("FTC_SCREENSHOTS"):
        kwargs["device_scale_factor"] = 2  # test_screenshots.py retakes the README pictures at 2x
    ctx = playwright_instance.chromium.launch_persistent_context(
        str(tmp_path / "chrome-profile"),
        headless=True,
        args=[f"--disable-extensions-except={EXT_DIR}", f"--load-extension={EXT_DIR}"],
        **kwargs,
    )
    yield ctx
    ctx.close()


def _extensions_info(ctx, developer_mode: bool = False) -> list[dict]:
    page = ctx.new_page()
    page.goto("chrome://extensions")
    info = page.evaluate(
        """async (devMode) => {
            const dp = chrome.developerPrivate;
            const call = (fn, ...args) => new Promise(r => fn.call(dp, ...args, r));
            let info = [];
            for (let i = 0; i < 50 && !info.length; i++) {
                info = await call(dp.getExtensionsInfo, {includeDisabled: true});
                if (!info.length) await new Promise(r => setTimeout(r, 100));
            }
            if (devMode && info.length) {
                // Chrome only reports manifest warnings in developer mode, so turn it on
                // and reload the extension to collect them.
                await call(dp.updateProfileConfiguration, {inDeveloperMode: true});
                await call(dp.reload, info[0].id, {failQuietly: true});
                await new Promise(r => setTimeout(r, 1000));
                info = await call(dp.getExtensionsInfo, {includeDisabled: true});
            }
            return info.map(e => ({id: e.id, name: e.name, state: e.state,
                                   manifestErrors: e.manifestErrors || [],
                                   installWarnings: e.installWarnings || []}));
        }""",
        developer_mode,
    )
    page.close()
    return info


@pytest.fixture
def ext_id(browser) -> str:
    info = _extensions_info(browser)
    assert len(info) == 1, info
    return info[0]["id"]


@pytest.fixture
def open_popup(browser, ext_id):
    def open_():
        page = browser.new_page()
        page.goto(f"chrome-extension://{ext_id}/popup.html")
        return page
    return open_


def set_token(page, token: str = TOKEN) -> None:
    if not page.locator("#settingsDrawer").evaluate("d => d.open"):
        page.click("#settingsDrawer summary")
    page.fill("#tokenInput", token)


def seed(hub) -> None:
    hub.put("/sdcard/FIRST/blocks/BlueClose.blk", "<xml>blue close</xml>")
    hub.put("/sdcard/FIRST/blocks/BlueClose.js", "// generated")
    hub.put(f"{TEAMCODE}/AutoBlue.java", OPMODE)


def log_text(page) -> str:
    return page.locator("#logConsole").inner_text()


# ---- manifest -------------------------------------------------------------------------

def test_manifest_is_valid_json_with_expected_permissions():
    m = json.loads((EXT_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert m["manifest_version"] == 3
    assert m["permissions"] == ["storage"]
    assert m["host_permissions"] == [f"http://127.0.0.1:{HELPER_PORT}/*", "http://192.168.43.1:8080/*"]
    scripts = m["content_scripts"]
    assert {js for cs in scripts for js in cs["js"]} == {"editor_main.js", "editor_bridge.js"}
    assert all(cs["matches"] == ["http://192.168.43.1:8080/FtcBlocks.html*"] for cs in scripts)
    for cs in scripts:
        for js in cs["js"]:
            assert (EXT_DIR / js).is_file(), js
    assert m["browser_specific_settings"]["gecko"]["id"]
    for path in list(m["icons"].values()) + [m["action"]["default_popup"]]:
        assert (EXT_DIR / path).is_file(), path


def test_chrome_loads_extension_without_manifest_warnings(browser):
    info = _extensions_info(browser, developer_mode=True)
    assert len(info) == 1
    assert info[0]["state"] == "ENABLED"
    assert info[0]["manifestErrors"] == []
    assert info[0]["installWarnings"] == []


# ---- popup ----------------------------------------------------------------------------

def test_helper_offline_shows_hint(open_popup):
    if _port_listening(HELPER_PORT):
        pytest.skip(f"port {HELPER_PORT} is in use")
    page = open_popup()
    # Never set up: one card that sends them to the setup page, which says how to start the helper.
    expect(page.locator("#setupCard")).to_contain_text("helper program has to be running")
    expect(page.locator("#mainUi")).to_be_hidden()
    set_token(page)
    expect(page.locator("#setupCard")).to_be_hidden()
    expect(page.locator("#helperBadge")).to_have_text("Offline")
    expect(page.locator("#connText")).to_have_text("Helper not running")
    expect(page.locator("#syncHint")).to_contain_text("Start the helper on this laptop")
    expect(page.locator("#syncBtn")).to_be_disabled()


def test_tabs_show_only_backup_or_restore_fields(open_popup):
    page = open_popup()
    set_token(page)
    # Opens on Back up: the note and button show, the restore fields don't.
    expect(page.locator("#tabBackup")).to_have_attribute("aria-selected", "true")
    expect(page.locator("#noteInput")).to_be_visible()
    expect(page.locator("#syncBtn")).to_be_visible()
    expect(page.locator("#commitSelect")).to_be_hidden()
    expect(page.locator("#restoreBtn")).to_be_hidden()

    page.click("#tabRestore")
    expect(page.locator("#tabRestore")).to_have_attribute("aria-selected", "true")
    expect(page.locator("#commitSelect")).to_be_visible()
    expect(page.locator("#noteInput")).to_be_hidden()
    expect(page.locator("#syncBtn")).to_be_hidden()

    # Arrow keys move between tabs, like any tab list.
    page.focus("#tabRestore")
    page.keyboard.press("ArrowLeft")
    expect(page.locator("#tabBackup")).to_be_focused()
    expect(page.locator("#noteInput")).to_be_visible()
    # More options stays reachable from both tabs.
    expect(page.locator("#settingsDrawer summary")).to_be_visible()


def test_wifi_names_save_without_a_save_button(open_popup):
    page = open_popup()
    if not page.locator("#settingsDrawer").evaluate("d => d.open"):
        page.click("#settingsDrawer summary")
    expect(page.get_by_label("Robot Wi-Fi")).to_be_visible()
    page.get_by_label("Robot Wi-Fi").press_sequentially("FTC-12345-RC")
    page.get_by_label("Internet Wi-Fi").press_sequentially("SchoolWiFi")
    expect(page.locator("#settingsSaved")).to_have_text("Saved")
    page.close()
    page = open_popup()  # nothing was clicked away from, and the names are still there
    expect(page.locator("#hubSsidInput")).to_have_value("FTC-12345-RC")
    expect(page.locator("#internetSsidInput")).to_have_value("SchoolWiFi")


def test_badges_token_field_and_note_validation(helper_on_47821, hub, open_popup):
    helper_on_47821()
    page = open_popup()
    expect(page.locator("#helperBadge")).to_have_text("Online")
    expect(page.locator("#hubBadge")).to_have_text("Reachable")
    expect(page.locator("#connText")).to_have_text("Not set up")
    # Set up by hand with no paired extension, and no token here yet: a card says so
    # and hides the backup controls.
    expect(page.locator("#setupCard")).to_contain_text("Pair this browser")
    expect(page.locator("#mainUi")).to_be_hidden()

    set_token(page)
    expect(page.locator("#setupCard")).to_be_hidden()
    expect(page.locator("#connText")).to_have_text("Connected to FTC-TEST-RC")
    page.fill("#noteInput", "Tuned intake")
    expect(page.locator("#tokenInput")).to_have_attribute("type", "password")
    expect(page.locator("#syncBtn")).to_be_enabled()
    page.fill("#noteInput", "   ")
    expect(page.locator("#syncBtn")).to_be_disabled()
    expect(page.locator("#syncHint")).to_contain_text("Type what you changed")

    # The token survives closing and reopening the popup.
    page.close()
    page = open_popup()
    expect(page.locator("#setupCard")).to_be_hidden()
    expect(page.locator("#tokenInput")).to_have_value(TOKEN)

    hub.down()
    expect(page.locator("#hubBadge")).to_have_text("Offline", timeout=8000)
    expect(page.locator("#connText")).to_have_text("Robot not connected")


def test_full_sync_from_popup(helper_on_47821, hub, robot_repo, open_popup):
    helper_on_47821()
    seed(hub)
    page = open_popup()
    set_token(page)
    page.check("#statusChips input[value='compiles only']", force=True)
    page.fill("#noteInput", "Raised lift speed")
    page.click("#syncBtn")
    expect(page.locator("#logConsole")).to_contain_text("Sync complete at", timeout=20000)
    expect(page.locator("#resultMsg")).to_have_text(re.compile(r"^✓?\s*Backed up at"))
    expect(page.locator("#resultMsg")).to_contain_text(": All Java.")
    # No Blocks editor is open, so only Java is backed up.
    assert git(robot_repo, "log", "-1", "--format=%s") == "Java: Raised lift speed - compiles only"
    expect(page.locator("#scopeText")).to_contain_text("Backing up: all Java")
    expect(page.locator("#noteInput")).to_have_value("")

    # Same Hub contents again: no new commit, and the popup says so.
    page.fill("#noteInput", "Nothing changed")
    page.click("#syncBtn")
    expect(page.locator("#logConsole")).to_contain_text("Nothing changed since the last backup", timeout=20000)


def test_back_up_all_blocks_programs(helper_on_47821, hub, robot_repo, open_popup):
    """More options: every Blocks program on the Hub, after saying so and a confirm."""
    helper_on_47821()
    seed(hub)
    for name in ("AutoRed", "TeleOpMain"):
        hub.put(f"/sdcard/FIRST/blocks/{name}.blk", f"<xml>{name}</xml>")
        hub.put(f"/sdcard/FIRST/blocks/{name}.js", f"// {name}")
    page = open_popup()
    set_token(page)  # opens More options
    # No note yet: it says to write one first, and there's nothing to confirm.
    page.click("#syncAllBtn")
    expect(page.locator("#syncAllConfirm")).to_contain_text("First type what you changed")
    expect(page.locator("#syncAllGoBtn")).to_be_hidden()
    page.click("#syncAllCancelBtn")
    expect(page.locator("#syncAllConfirm")).to_be_hidden()

    page.fill("#noteInput", "Start of season")
    page.click("#syncAllBtn")
    expect(page.locator("#syncAllConfirm")).to_contain_text("every Blocks program on the Hub, even teammates' unfinished")
    expect(page.locator("#syncAllConfirm")).to_contain_text('"Start of season" and "Works on robot"')
    page.click("#syncAllGoBtn")
    expect(page.locator("#logConsole")).to_contain_text("Sync complete at", timeout=20000)
    expect(page.locator("#syncAllConfirm")).to_be_hidden()
    expect(page.locator("#resultMsg")).to_contain_text(": All Blocks programs + all Java.")
    assert git(robot_repo, "log", "-1", "--format=%s") == "Start of season - tested on bot"
    files = git(robot_repo, "ls-files", ROBOT).splitlines()
    assert {f"{ROBOT}/blocks/{n}" for n in ("AutoRed.blk", "AutoRed.js", "TeleOpMain.blk", "TeleOpMain.js")} <= set(files)


def test_second_robot_from_the_popup(helper_on_47821, hub, robot_repo, open_popup):
    """A second Hub: the popup asks which robot it is, then backs it up into its own folder."""
    helper_on_47821()
    seed(hub)
    page = open_popup()
    set_token(page)
    page.fill("#noteInput", "First robot")
    page.click("#syncBtn")
    expect(page.locator("#logConsole")).to_contain_text("Sync complete at", timeout=20000)
    expect(page.locator("#connText")).to_have_text("Connected to FTC-TEST-RC", timeout=8000)
    page.close()

    hub.set(serial="secondhub0000002", device_name="17346-RC-B")
    page = open_popup()
    set_token(page)
    expect(page.locator("#newHubCard")).to_be_visible(timeout=8000)
    expect(page.locator("#connText")).to_have_text("Connected to a new Hub")
    expect(page.locator("#newRobotName")).to_have_value("17346-RC-B")
    expect(page.locator("#sameRobotSelect option")).to_have_text(["FTC-TEST-RC"])
    page.fill("#noteInput", "Mini's first backup")
    expect(page.locator("#syncBtn")).to_be_disabled()
    expect(page.locator("#syncHint")).to_have_text("First tell Salsanator which robot this Hub is, above.")
    page.fill("#newRobotName", "Mini")
    page.click("#newRobotBtn")
    expect(page.locator("#newHubCard")).to_be_hidden(timeout=8000)
    expect(page.locator("#connText")).to_have_text("Connected to Mini")
    expect(page.locator("#syncBtn")).to_be_enabled()
    page.click("#syncBtn")
    expect(page.locator("#logConsole")).to_contain_text("Sync complete at", timeout=20000)
    assert git(robot_repo, "log", "-1", "--format=%s") == "Mini: Java: Mini's first backup - tested on bot"
    assert "robots/Mini/java/src/org/firstinspires/ftc/teamcode/AutoBlue.java" in git(robot_repo, "ls-files")

    # The backup list is Mini's own.
    page.click("#tabRestore")
    expect(page.locator("#commitSelect option")).to_have_count(2)  # placeholder and Mini's backup
    expect(page.locator("#commitSelect option").nth(1)).to_contain_text("Mini's first backup")
    page.click("#tabBackup")

    # Rename under More options: the folder moves.
    expect(page.locator("#robotNameInput")).to_have_value("Mini")
    expect(page.locator("#renameRobotBtn")).to_be_disabled()
    page.fill("#robotNameInput", "Mini Bot")
    page.click("#renameRobotBtn")
    expect(page.locator("#renameMsg")).to_have_text("Renamed to Mini Bot", timeout=8000)
    expect(page.locator("#connText")).to_have_text("Connected to Mini Bot")
    assert git(robot_repo, "log", "-1", "--format=%s") == "Rename robot Mini to Mini Bot"
    assert "robots/Mini Bot/java/" in git(robot_repo, "ls-files")
    page.fill("#robotNameInput", "FTC-TEST-RC")
    page.click("#renameRobotBtn")
    expect(page.locator("#renameMsg")).to_contain_text('There is already a robot named "FTC-TEST-RC"')
    expect(page.locator("#renameMsg")).to_have_class("saved-msg rename-error")

    # The laptop joins the other robot's Hub while the popup is open: the header follows it.
    hub.set(serial=FAKE_SERIAL)
    expect(page.locator("#connText")).to_have_text("Connected to FTC-TEST-RC", timeout=10000)
    expect(page.locator("#logConsole")).to_contain_text("Now connected to FTC-TEST-RC's Hub (was Mini Bot).")
    expect(page.locator("#robotNameInput")).to_have_value("FTC-TEST-RC")


def test_push_error_is_shown(helper_on_47821, hub, robot_repo, open_popup):
    helper_on_47821()
    git(robot_repo, "remote", "set-url", "origin", str(robot_repo.parent / "missing.git"))
    seed(hub)
    page = open_popup()
    set_token(page)
    page.check("#pushCheck")
    page.fill("#noteInput", "Try a push")
    page.click("#syncBtn")
    expect(page.locator("#logConsole")).to_contain_text("Push to GitHub failed", timeout=20000)
    assert "Sync complete at" in log_text(page)


def test_stuck_hub_says_to_restart_it(helper_on_47821, hub, robot_repo, open_popup):
    helper_on_47821()
    seed(hub)
    hub.set(offline_sticky=True)  # the network answers, adb stays "offline"
    page = open_popup()
    set_token(page)
    page.wait_for_timeout(500)  # the token is saved
    page.reload()  # opened again, like a student clicking the icon, with the token set
    expect(page.locator("#connText")).to_have_text("Robot stuck: restart the Hub", timeout=20000)
    expect(page.locator("#resultMsg")).to_contain_text("Turn the Hub off and on")
    page.check("#statusChips input[value='compiles only']", force=True)
    page.fill("#noteInput", "While stuck")
    page.click("#syncBtn")
    expect(page.locator("#logConsole")).to_contain_text("connection is stuck", timeout=20000)
    expect(page.locator("#syncBtn")).to_be_enabled(timeout=20000)
    expect(page.locator("#resultMsg")).to_contain_text("Your code on the Hub is safe")
    expect(page.locator("#noteInput")).to_have_value("While stuck")  # kept for the retry
    # Restarted: the next backup works and the light turns green again.
    hub.set(offline_sticky=False)
    page.click("#syncBtn")
    expect(page.locator("#resultMsg")).to_contain_text("Backed up at", timeout=20000)
    expect(page.locator("#connText")).to_have_text("Connected to FTC-TEST-RC", timeout=20000)


def test_wrong_token_shows_mismatch(helper_on_47821, hub, robot_repo, open_popup):
    helper_on_47821()
    seed(hub)
    head = git(robot_repo, "rev-parse", "HEAD")
    page = open_popup()
    set_token(page, "w" * 32)
    page.fill("#noteInput", "Should not land")
    page.click("#syncBtn")
    expect(page.locator("#logConsole")).to_contain_text("Wrong helper token: fix it under More options")
    assert git(robot_repo, "rev-parse", "HEAD") == head


def test_restore_picker_inline_confirm_and_collision(helper_on_47821, hub, robot_repo, open_popup):
    helper = helper_on_47821()
    seed(hub)
    helper.sync({"note": "Baseline", "status": "tested on bot", "autoWifi": False})
    short = git(robot_repo, "rev-parse", "--short", "HEAD")
    before = hub.snapshot()

    page = open_popup()
    set_token(page)
    page.click("#tabRestore")
    expect(page.locator("#commitSelect option")).to_have_count(2)  # placeholder + the robot's backup
    expect(page.locator("#restoreBtn")).to_be_disabled()
    page.select_option("#commitSelect", short)
    expect(page.locator("#restorePrefixInput")).to_have_value(re.compile(r"^[A-Z][a-z]{2}\d{1,2}_\d{3,4}[ap]m$"))

    boxes = page.locator("#fileList input[type=checkbox]")
    expect(boxes).to_have_count(2)  # BlueClose.blk and AutoBlue.java; its .js travels with the .blk
    assert [g.inner_text() for g in page.locator(".file-group").all()] == ["Blocks", "Java"]
    assert not any(b.is_checked() for b in boxes.all())
    expect(page.locator("#restoreBtn")).to_be_disabled()

    # Bad prefix blocks the button with an inline message.
    page.check("#fileList input[value='blocks/BlueClose.blk']")
    page.check(f"#fileList input[value='java/src/org/firstinspires/ftc/teamcode/AutoBlue.java']")
    expect(page.locator("#fileCount")).to_have_text("2 of 2 picked")
    page.click("#restoreAdvanced summary")
    page.fill("#restorePrefixInput", "9bad")
    expect(page.locator("#prefixError")).to_be_visible()
    expect(page.locator("#restoreBtn")).to_be_disabled()
    page.fill("#restorePrefixInput", f"Restored_{short}")
    expect(page.locator("#restoreBtn")).to_be_enabled()

    # Restore asks inline first; Cancel sends nothing.
    page.click("#restoreBtn")
    expect(page.locator("#restoreConfirm")).to_be_visible()
    expect(page.locator("#restoreConfirmText")).to_contain_text(f"Put Restored_{short}_BlueClose.blk")
    page.click("#restoreCancelBtn")
    expect(page.locator("#restoreConfirm")).to_be_hidden()
    assert hub.snapshot() == before

    page.click("#restoreBtn")
    page.click("#restoreConfirmBtn")
    expect(page.locator("#logConsole")).to_contain_text("Restored 3 files", timeout=20000)
    expect(page.locator("#logConsole")).to_contain_text("Java class names were updated")
    expect(page.locator("#restoreHint")).to_contain_text(f"Restored: Restored_{short}_BlueClose,")
    assert f"Restored_{short}_BlueClose.blk" in hub.files("/sdcard/FIRST/blocks")
    assert f"Restored_{short}_BlueClose.js" in hub.files("/sdcard/FIRST/blocks")
    restored = hub.read(f"{TEAMCODE}/Restored_{short}_AutoBlue.java")
    assert f"public class Restored_{short}_AutoBlue" in restored

    # Same restore again: the popup lists the clashing names.
    page.click("#restoreBtn")
    page.click("#restoreConfirmBtn")
    expect(page.locator("#logConsole")).to_contain_text("already exist on the Hub", timeout=20000)
    assert f"Restored_{short}_AutoBlue.java" in log_text(page)


def test_popup_closed_mid_sync_shows_result_on_reopen(helper_on_47821, hub, robot_repo, open_popup):
    helper = helper_on_47821()
    seed(hub)
    hub.set(delay_s=1.0)  # every fake adb call waits 1 s, so the sync takes a few seconds
    page = open_popup()
    set_token(page)
    page.fill("#noteInput", "Closed the popup")
    page.click("#syncBtn")
    deadline = time.time() + 20
    while time.time() < deadline and helper._busy_kind != "sync":
        time.sleep(0.02)
    assert helper._busy_kind == "sync", "sync never started"
    page.close()  # what happens when the student clicks back into the Hub page

    page = open_popup()
    expect(page.locator("#logConsole")).to_contain_text("still running when the popup closed")
    expect(page.locator("#syncBtn .spinner")).to_be_visible()
    expect(page.locator("#syncBtn")).to_be_disabled()
    expect(page.locator("#logConsole")).to_contain_text(
        "Result of the sync started before the popup closed", timeout=20000)
    expect(page.locator("#logConsole")).to_contain_text("Sync complete at")
    expect(page.locator("#syncBtn .spinner")).to_be_hidden()
    assert git(robot_repo, "log", "-1", "--format=%s") == "Java: Closed the popup - tested on bot"
    # The draft note was cleared because the sync succeeded.
    expect(page.locator("#noteInput")).to_have_value("")

    # Reopening again shows nothing new: the marker was cleared.
    page.close()
    page = open_popup()
    expect(page.locator("#helperBadge")).to_have_text("Online")
    assert "before the popup closed" not in log_text(page)


def test_note_draft_survives_reopen(helper_on_47821, hub, open_popup):
    helper_on_47821()
    page = open_popup()
    set_token(page)
    page.check("#statusChips input[value='untested draft']", force=True)
    page.fill("#noteInput", "Half typed")
    page.close()
    page = open_popup()
    expect(page.locator("#noteInput")).to_have_value("Half typed")
    expect(page.locator("#statusChips input[value='untested draft']")).to_be_checked()


# ---- the Hub's Blocks editor (faked at the Hub's address with Playwright routes) -------

HUB_PAGE = "http://192.168.43.1:8080/?page=FtcBlocks.html?project=LogGamepad&pop=true"
HUB_FRAME = """<!DOCTYPE html><html><body>
<iframe id="f" src="/FtcBlocks.html?project=LogGamepad" style="width:800px;height:400px"></iframe>
</body></html>"""
# Just the editor globals editor_main.js relies on (see the Hub's blocks/vars.js and
# FtcBlocks_common.js): workspace, currentProjectName, savedBlkFileContent,
# blocksFinishedLoading, getCurrentBlkFileContent(), and the #saveSuccess message.
FAKE_EDITOR = """<!DOCTYPE html><html><body>
<button id="save" onclick="save()">Save</button>
<span id="saveSuccess" style="display:none">Save completed successfully.</span>
<span id="saveFailure" style="display:none"></span>
<script>
var currentProjectName = new URLSearchParams(location.search).get("project");
var savedBlkFileContent = "<xml>v1</xml>";
var current = "<xml>v1</xml>";
var listeners = [];
var blocksFinishedLoading = true;
var workspace = { addChangeListener: function (f) { listeners.push(f); } };
function getCurrentBlkFileContent() { return current; }
function edit(v) { current = v; listeners.forEach(function (f) { f({ type: "change" }); }); }
function save() {
  savedBlkFileContent = current;
  document.getElementById("saveSuccess").style.display = "inline-block";
}
</script></body></html>"""


@pytest.fixture
def hub_editor(browser):
    def handle(route):
        url = route.request.url
        body = FAKE_EDITOR if "/FtcBlocks.html" in url.split("?")[0] else HUB_FRAME
        route.fulfill(status=200, content_type="text/html", body=body)
    browser.route("http://192.168.43.1:8080/**", handle)

    def open_():
        page = browser.new_page()
        page.goto(HUB_PAGE)
        frame = page.frame_locator("#f")
        expect(frame.locator("#save")).to_be_visible()
        editor = next(f for f in page.frames if f.url.startswith("http://192.168.43.1:8080/FtcBlocks.html"))
        return page, frame, editor
    return open_


def test_open_blocks_program_unsaved_warning_and_sync(helper_on_47821, hub, robot_repo, open_popup, hub_editor):
    helper_on_47821()
    seed(hub)
    hub.put("/sdcard/FIRST/blocks/LogGamepad.blk", "<xml>v1</xml>")
    hub.put("/sdcard/FIRST/blocks/LogGamepad.js", "// v1")
    hub_page, frame, editor = hub_editor()

    page = open_popup()
    set_token(page)
    expect(page.locator("#scopeText")).to_have_text("Backing up: LogGamepad + all Java", timeout=8000)
    expect(page.locator("#blocksStatus")).to_have_text("LogGamepad: never backed up", timeout=8000)
    expect(page.locator("#javaStatus")).to_have_text("All Java: never backed up")
    expect(page.locator("#heatMeter")).to_have_text("Mild: changes only on the robot. Back them up!")
    expect(page.locator("#unsavedWarning")).to_be_hidden()

    # A change in the editor that is not saved: label in the editor, warning in the popup.
    editor.evaluate("edit('<xml>v2</xml>')")
    expect(frame.locator("#ftcSyncNotSaved")).to_be_visible()
    expect(page.locator("#unsavedWarning")).to_contain_text('"LogGamepad" is not saved', timeout=8000)

    # Sync still works (it warns, it does not block) and backs up only LogGamepad + Java.
    page.fill("#noteInput", "Logged triggers")
    expect(page.locator("#syncBtn")).to_be_enabled()
    page.click("#syncBtn")
    expect(page.locator("#logConsole")).to_contain_text("Sync complete at", timeout=20000)
    assert "unsaved changes in the Blocks editor" in log_text(page)
    assert git(robot_repo, "log", "-1", "--format=%s") == "LogGamepad: Logged triggers - tested on bot"
    files = git(robot_repo, "ls-files", ROBOT).splitlines()
    assert f"{ROBOT}/blocks/LogGamepad.blk" in files and f"{ROBOT}/blocks/LogGamepad.js" in files
    assert f"{ROBOT}/blocks/BlueClose.blk" not in files
    expect(page.locator("#blocksStatus")).to_contain_text("LogGamepad: backed up ", timeout=8000)
    expect(page.locator("#javaStatus")).to_contain_text("All Java: backed up ")
    # Push is off, so the backup is on this laptop only.
    expect(page.locator("#heatMeter")).to_have_text("Hot: backed up on this laptop, not on GitHub yet.")

    # Saving clears both cues. (The fake save does not write to the fake Hub.)
    frame.locator("#save").click()
    expect(frame.locator("#ftcSyncNotSaved")).to_be_hidden()
    expect(page.locator("#unsavedWarning")).to_be_hidden(timeout=8000)

    # On the Hub the program changed since the backup.
    hub.put("/sdcard/FIRST/blocks/LogGamepad.blk", "<xml>v3</xml>")
    page.close()
    page = open_popup()
    expect(page.locator("#blocksStatus")).to_contain_text("LogGamepad: changed since the backup on", timeout=8000)

    # Getting an old version back starts with the open program already ticked.
    page.click("#tabRestore")
    expect(page.locator("#commitSelect option")).to_have_count(2)  # placeholder and the robot's backup
    page.select_option("#commitSelect", index=1)
    expect(page.locator("#fileList input[value='blocks/LogGamepad.blk']")).to_be_checked()
    expect(page.locator("#fileCount")).to_have_text("1 of 2 picked")
    expect(page.locator("#restoreBtnLabel")).to_have_text("Restore as a copy")
    hub_page.close()


def test_restore_with_original_names_onto_empty_hub(helper_on_47821, hub, robot_repo, open_popup):
    helper = helper_on_47821()
    seed(hub)
    helper.sync({"note": "Baseline", "status": "tested on bot", "autoWifi": False})
    short = git(robot_repo, "rev-parse", "--short", "HEAD")
    for f in hub.files():
        hub.remove("/sdcard/FIRST/" + f)  # a new or wiped Control Hub

    page = open_popup()
    set_token(page)
    page.click("#tabRestore")
    expect(page.locator("#commitSelect option")).to_have_count(2)  # placeholder + the robot's backup
    label = page.locator(f"#commitSelect option[value='{short}']").inner_text()
    assert re.match(r"^\w{3}, \w{3} \d{1,2}, \d{1,2}:\d{2}\s?[AP]M by Test Student - Baseline \(Works on robot\)$", label), label
    page.select_option("#commitSelect", short)
    # The picked backup's note is shown big, with its status, who made it and when.
    expect(page.locator("#commitNote")).to_have_text("Baseline")
    expect(page.locator("#commitStatus")).to_have_text("Works on robot")
    expect(page.locator("#commitMeta")).to_contain_text("by Test Student · ")
    expect(page.locator("#selectAllBtn")).to_have_text("Select all")
    page.click("#selectAllBtn")
    expect(page.locator("#fileCount")).to_have_text("2 of 2 picked")
    expect(page.locator("#selectAllBtn")).to_have_text("Select none")

    page.click("#restoreAdvanced summary")
    page.check("#keepNamesCheck")
    expect(page.locator("#prefixGroup")).to_be_hidden()
    expect(page.locator("#restoreBtnLabel")).to_have_text("Restore with original names")
    page.click("#restoreBtn")
    expect(page.locator("#restoreConfirmText")).to_contain_text("with the original names")
    page.click("#restoreConfirmBtn")
    expect(page.locator("#logConsole")).to_contain_text("Restored 3 files", timeout=20000)
    assert hub.files() == ["blocks/BlueClose.blk", "blocks/BlueClose.js",
                           "java/src/org/firstinspires/ftc/teamcode/AutoBlue.java"]
    assert hub.read(f"{TEAMCODE}/AutoBlue.java") == OPMODE

    # Again: everything is there now, so nothing is replaced.
    page.click("#restoreBtn")
    page.click("#restoreConfirmBtn")
    expect(page.locator("#logConsole")).to_contain_text("never replaces a program", timeout=20000)


def test_get_teammates_backups_button(helper_on_47821, robot_repo, open_popup, tmp_path):
    from test_integration import teammate_pushes
    helper_on_47821()
    page = open_popup()
    set_token(page)
    page.click("#tabRestore")
    expect(page.locator("#commitSelect option")).to_have_count(2)  # placeholder + repo init

    teammate_pushes(tmp_path, "notes.txt", "from the other laptop\n")
    try:
        expect(page.locator("#getTeamBtn")).to_be_enabled(timeout=15000)
    except AssertionError:
        state = page.evaluate("""() => ({conn: document.getElementById('connText').textContent,
            helper: document.getElementById('helperBadge').textContent,
            token: document.getElementById('tokenInput').value.length,
            syncHint: document.getElementById('syncHint').textContent})""")
        raise AssertionError(f"Get teammates' backups stayed disabled: {state}\n{log_text(page)}")
    # Switch Wi-Fi automatically is off, so it warns first that the laptop needs internet.
    page.click("#getTeamBtn")
    expect(page.locator("#pullConfirm")).to_contain_text("Switch Wi-Fi automatically is off")
    expect(page.locator("#getTeamBtn")).to_be_disabled()
    page.click("#pullCancelBtn")
    expect(page.locator("#pullConfirm")).to_be_hidden()
    expect(page.locator("#commitSelect option")).to_have_count(2)  # nothing fetched
    page.click("#getTeamBtn")
    page.click("#pullGoBtn")
    expect(page.locator("#pullMsg")).to_have_text("Got 1 new backup from GitHub.")
    expect(page.locator("#commitSelect option")).to_have_count(3)
    expect(page.locator("#commitSelect option").nth(1)).to_contain_text("by Teammate - Teammate changed notes.txt")
    expect(page.locator("#getTeamBtn")).to_have_text("Get latest changes from GitHub")
    expect(page.locator("#getTeamBtn")).to_be_enabled()

    # With Wi-Fi switching on, the helper handles the network, so no warning.
    page.evaluate("document.getElementById('settingsDrawer').open = true")
    page.check("#autoWifiCheck")
    page.click("#getTeamBtn")
    expect(page.locator("#pullMsg")).to_have_text("Up to date: no new backups on GitHub.")
    expect(page.locator("#pullConfirm")).to_be_hidden()

    git(robot_repo, "remote", "set-url", "origin", str(tmp_path / "missing.git"))
    page.click("#getTeamBtn")
    expect(page.locator("#pullMsg")).to_contain_text("Couldn't get the latest changes:")


def test_typing_before_storage_loads_keeps_the_token(helper_on_47821, browser, ext_id):
    """The popup reads saved settings after it is drawn; a token typed first must survive."""
    helper_on_47821()
    page = browser.new_page()
    page.add_init_script("""
        const area = (globalThis.browser || globalThis.chrome).storage.local;
        const get = area.get.bind(area);
        area.get = (keys) => {  // read now, answer late
            const read = get(keys);
            return new Promise((r) => setTimeout(() => r(read), 800));
        };
    """)
    page.goto(f"chrome-extension://{ext_id}/popup.html")
    set_token(page)
    page.fill("#noteInput", "Typed early")
    page.wait_for_timeout(1500)
    expect(page.locator("#tokenInput")).to_have_value(TOKEN)
    expect(page.locator("#noteInput")).to_have_value("Typed early")
    expect(page.locator("#syncHint")).not_to_have_text("Finish setup first.")


# ---- first-run setup page -------------------------------------------------------------

@pytest.fixture
def setup_helper_on_47821(make_config, tmp_path):
    """Start the helper the way main() does, from a config file that may be incomplete."""
    servers = []

    def start(drop=("helper_token", "code_repo_path"), **overrides):
        raw = make_config(**{"repo_search_dirs": [str(tmp_path)], **overrides})
        for key in drop:
            raw.pop(key, None)
        path = tmp_path / "config.local.json"
        path.write_text(json.dumps(raw))
        tool_root = tmp_path / "tool"
        tool_root.mkdir(exist_ok=True)
        setup = lh.Setup(path, tool_root=tool_root, log=lambda m: None)
        cfg = setup.try_load()
        helper = lh.Helper(cfg, log=lambda m: None) if cfg else None
        try:
            srv = lh.make_server(helper, port=HELPER_PORT, setup=setup)
        except OSError as e:
            pytest.skip(f"port {HELPER_PORT} is in use (is a real helper running?): {e}")
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        servers.append(srv)
        return srv, path

    yield start
    for srv in servers:
        srv.shutdown()
        srv.server_close()


def test_first_run_setup_from_the_extension(setup_helper_on_47821, hub, robot_repo, browser, ext_id):
    srv, path = setup_helper_on_47821(drop=("helper_token", "code_repo_path", "hub_ssid"))
    hub.set(network="FTC-4321-RC")
    seed(hub)
    popup = browser.new_page()
    # The first popup opens the setup page by itself.
    with browser.expect_page() as new_page:
        popup.goto(f"chrome-extension://{ext_id}/popup.html")
    page = new_page.value
    expect(popup.locator("#setupCard")).to_contain_text("Let's get you set up")
    expect(popup.locator("#mainUi")).to_be_hidden()
    page.wait_for_load_state()
    assert page.url.endswith("/onboarding.html")

    # The robot repo was found and picked; the Wi-Fi it's on looks like a robot's, so it
    # fills Robot Wi-Fi; push is ticked because the repo has a GitHub-style remote.
    first = page.locator("#repoList .repo").first
    expect(first).to_contain_text("robot")
    expect(first).to_contain_text("looks like robot code")
    expect(first.locator("input")).to_be_checked()
    expect(page.locator("#wifiNow")).to_contain_text("FTC-4321-RC")
    expect(page.locator("#hubSsidInput")).to_have_value("FTC-4321-RC")
    expect(page.locator("#checks")).to_contain_text("Git is installed")
    expect(page.locator("#checks")).to_contain_text("adb is installed")
    expect(page.locator("#pushCheck")).to_be_checked()
    page.fill("#internetSsidInput", "SchoolWiFi")
    mac = sys.platform == "darwin"  # only a Mac asks for the Wi-Fi passwords
    expect(page.locator("#internetPasswordInput")).to_be_visible(visible=mac)
    expect(page.locator("#macPasswordNote")).to_be_visible(visible=mac)
    if mac:
        page.fill("#internetPasswordInput", "school-pass")
    page.uncheck("#pushCheck")
    page.click("#finishBtn")
    expect(page.locator("#doneCard")).to_be_visible()
    expect(page.locator("#doneText")).to_contain_text(str(robot_repo.resolve()))

    saved = json.loads(path.read_text())
    assert saved["allowed_origins"] == [f"chrome-extension://{ext_id}"]
    assert saved["hub_ssid"] == "FTC-4321-RC" and saved["internet_ssid"] == "SchoolWiFi"
    assert saved.get("wifi_passwords", {}) == ({"SchoolWiFi": "school-pass"} if mac else {})
    assert srv.helper is not None

    # The popup now has the token and settings, and backs up with no pasting.
    popup.close()
    popup = browser.new_page()
    popup.goto(f"chrome-extension://{ext_id}/popup.html")
    expect(popup.locator("#setupCard")).to_be_hidden()
    expect(popup.locator("#tokenInput")).to_have_value(saved["helper_token"])
    expect(popup.locator("#internetSsidInput")).to_have_value("SchoolWiFi")
    expect(popup.locator("#pushCheck")).not_to_be_checked()
    popup.fill("#noteInput", "First backup")
    popup.click("#syncBtn")
    expect(popup.locator("#resultMsg")).to_contain_text("Backed up", timeout=30000)

    # Cleared browser data: the popup gets the token back from the helper by itself.
    popup.evaluate("chrome.storage.local.remove('helperToken')")
    popup.close()
    popup = browser.new_page()
    popup.goto(f"chrome-extension://{ext_id}/popup.html")
    expect(popup.locator("#tokenInput")).to_have_value(saved["helper_token"])
    expect(popup.locator("#setupCard")).to_be_hidden()


def test_setup_page_change_repo_later(setup_helper_on_47821, robot_repo, browser, ext_id, tmp_path):
    srv, path = setup_helper_on_47821()
    page = browser.new_page()
    page.goto(f"chrome-extension://{ext_id}/onboarding.html")
    page.click("#finishBtn")
    expect(page.locator("#doneCard")).to_be_visible()
    second = tmp_path / "ftc-2025"
    second.mkdir()
    git(second, "init", "-q")
    page.goto(f"chrome-extension://{ext_id}/onboarding.html")
    expect(page.locator("#finishBtn")).to_have_text("Save")
    page.check("input[name=repo][value='__path']")
    page.fill("#repoPathInput", str(second))
    page.click("#finishBtn")
    expect(page.locator("#doneCard")).to_be_visible()
    assert srv.helper.repo == second.resolve()
    assert json.loads(path.read_text())["code_repo_path"] == second.as_posix()


def test_setup_page_shows_a_bad_folder_error(setup_helper_on_47821, browser, ext_id, tmp_path):
    setup_helper_on_47821()
    page = browser.new_page()
    page.goto(f"chrome-extension://{ext_id}/onboarding.html")
    page.check("input[name=repo][value='__path']")
    page.fill("#repoPathInput", str(tmp_path / "nope"))
    page.click("#finishBtn")
    expect(page.locator("#setupError")).to_contain_text("does not exist")
    expect(page.locator("#doneCard")).to_be_hidden()


def test_setup_page_waits_for_the_helper(browser, ext_id):
    if _port_listening(HELPER_PORT):
        pytest.skip(f"port {HELPER_PORT} is in use")
    page = browser.new_page()
    page.goto(f"chrome-extension://{ext_id}/onboarding.html")
    expect(page.locator("#offlineCard")).to_be_visible()
    expect(page.locator("#startCmd")).to_contain_text("start-helper")


def test_another_extension_paired_shows_how_to_pair(setup_helper_on_47821, browser, ext_id):
    setup_helper_on_47821(drop=(), allowed_origins=["chrome-extension://" + "p" * 32])
    popup = browser.new_page()
    popup.goto(f"chrome-extension://{ext_id}/popup.html")
    expect(popup.locator("#setupCard")).to_contain_text("Pair this browser")
    page = browser.new_page()
    page.goto(f"chrome-extension://{ext_id}/onboarding.html")
    expect(page.locator("#notPairedCard")).to_be_visible()
    expect(page.locator("#pairCmd")).to_contain_text("--pair")


def test_live_wifi_steps_on_get_latest_and_backup(helper_on_47821, hub, robot_repo, open_popup):
    helper_on_47821()
    seed(hub)
    hub.set(wifi_delay_s=1.2)  # a real Wi-Fi switch takes seconds
    page = open_popup()
    set_token(page)
    page.check("#autoWifiCheck")
    page.fill("#internetSsidInput", "PitHotspot")

    page.click("#tabRestore")
    page.click("#getTeamBtn")  # switching is on: no warning first
    expect(page.locator("#pullConfirm")).to_be_hidden()
    steps = page.locator("#pullSteps")
    expect(steps.locator("li.now")).to_have_text("Switching to Internet Wi-Fi...", timeout=5000)
    expect(page.locator("#getTeamBtn")).to_contain_text("Switching to Internet Wi-Fi")
    expect(steps).to_contain_text("The robot is disconnected for a moment")
    expect(steps).to_contain_text("Why does the Wi-Fi switch?")  # first time only
    expect(page.locator("#pullMsg")).to_contain_text("GitHub", timeout=20000)
    expect(steps.locator("li.done")).to_have_text(
        ["Switched to Internet Wi-Fi", "Got changes from GitHub", "Back on Robot Wi-Fi"])
    expect(steps).not_to_contain_text("disconnected for a moment")
    steps.get_by_role("button", name="Got it").click()
    expect(steps).not_to_contain_text("Why does the Wi-Fi switch?")

    # A backup that pushes shows the same steps, and the one-time note stays gone.
    page.click("#tabBackup")
    page.check("#pushCheck")
    page.fill("#noteInput", "Faster arm")
    page.click("#syncBtn")
    sync_steps = page.locator("#syncSteps")
    expect(sync_steps.locator("li.now")).to_have_text("Switching to Internet Wi-Fi...", timeout=10000)
    expect(sync_steps).not_to_contain_text("Why does the Wi-Fi switch?")
    expect(page.locator("#resultMsg")).to_contain_text("Also sent to GitHub", timeout=30000)
    expect(sync_steps.locator("li.done")).to_have_count(5)
    expect(sync_steps.locator("li").last).to_have_text("Back on Robot Wi-Fi")


def test_no_wifi_steps_without_switching(helper_on_47821, hub, robot_repo, open_popup):
    helper_on_47821()
    seed(hub)
    page = open_popup()
    set_token(page)
    page.check("#pushCheck")
    page.fill("#noteInput", "No switching")
    page.click("#syncBtn")
    expect(page.locator("#resultMsg")).to_contain_text("Also sent to GitHub", timeout=30000)
    expect(page.locator("#syncSteps")).to_be_hidden()
