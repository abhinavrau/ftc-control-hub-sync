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
import socket
import threading
import time
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

import local_helper as lh  # noqa: E402
from conftest import TEAMCODE, TOKEN, git  # noqa: E402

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
    assert m["host_permissions"] == [f"http://127.0.0.1:{HELPER_PORT}/*"]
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
    expect(page.locator("#helperBadge")).to_have_text("Offline")
    expect(page.locator("#syncHint")).to_contain_text("Helper is offline")
    expect(page.locator("#syncBtn")).to_be_disabled()


def test_badges_token_field_and_note_validation(helper_on_47821, hub, open_popup):
    helper_on_47821()
    page = open_popup()
    expect(page.locator("#helperBadge")).to_have_text("Online")
    expect(page.locator("#hubBadge")).to_have_text("Reachable")
    # No token yet: banner warns, settings drawer opens itself, Sync stays off.
    expect(page.locator("#tokenWarning")).to_be_visible()
    assert page.locator("#settingsDrawer").evaluate("d => d.open")
    page.fill("#noteInput", "Tuned intake")
    expect(page.locator("#syncBtn")).to_be_disabled()

    set_token(page)
    expect(page.locator("#tokenWarning")).to_be_hidden()
    expect(page.locator("#tokenInput")).to_have_attribute("type", "password")
    expect(page.locator("#syncBtn")).to_be_enabled()
    page.fill("#noteInput", "   ")
    expect(page.locator("#syncBtn")).to_be_disabled()
    expect(page.locator("#syncHint")).to_contain_text("Write a note")

    # The token survives closing and reopening the popup.
    page.close()
    page = open_popup()
    expect(page.locator("#tokenWarning")).to_be_hidden()
    expect(page.locator("#tokenInput")).to_have_value(TOKEN)

    hub.down()
    expect(page.locator("#hubBadge")).to_have_text("Offline", timeout=8000)


def test_full_sync_from_popup(helper_on_47821, hub, robot_repo, open_popup):
    helper_on_47821()
    seed(hub)
    page = open_popup()
    set_token(page)
    page.select_option("#statusSelect", "compiles only")
    page.fill("#noteInput", "Raised lift speed")
    page.click("#syncBtn")
    expect(page.locator("#logConsole")).to_contain_text("Sync complete. Commit", timeout=20000)
    assert git(robot_repo, "log", "-1", "--format=%s") == "Raised lift speed - compiles only"
    expect(page.locator("#noteInput")).to_have_value("")

    # Same Hub contents again: no new commit, and the popup says so.
    page.fill("#noteInput", "Nothing changed")
    page.click("#syncBtn")
    expect(page.locator("#logConsole")).to_contain_text("No changes on the Hub", timeout=20000)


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
    assert "Sync complete. Commit" in log_text(page)


def test_wrong_token_shows_mismatch(helper_on_47821, hub, robot_repo, open_popup):
    helper_on_47821()
    seed(hub)
    head = git(robot_repo, "rev-parse", "HEAD")
    page = open_popup()
    set_token(page, "w" * 32)
    page.fill("#noteInput", "Should not land")
    page.click("#syncBtn")
    expect(page.locator("#logConsole")).to_contain_text("Token mismatch: check Helper token in settings")
    assert git(robot_repo, "rev-parse", "HEAD") == head


def test_restore_picker_inline_confirm_and_collision(helper_on_47821, hub, robot_repo, open_popup):
    helper = helper_on_47821()
    seed(hub)
    helper.sync({"note": "Baseline", "status": "tested on bot", "autoWifi": False})
    short = git(robot_repo, "rev-parse", "--short", "HEAD")
    before = hub.snapshot()

    page = open_popup()
    set_token(page)
    page.click("#restoreDrawer summary")
    expect(page.locator("#commitSelect option")).to_have_count(3)  # placeholder + 2 commits
    expect(page.locator("#restoreBtn")).to_be_disabled()
    page.select_option("#commitSelect", short)
    expect(page.locator("#restorePrefixInput")).to_have_value(f"Restored_{short}")

    boxes = page.locator("#fileList input[type=checkbox]")
    expect(boxes).to_have_count(2)  # BlueClose.blk and AutoBlue.java; its .js travels with the .blk
    assert [g.inner_text() for g in page.locator(".file-group").all()] == ["Blocks", "Java"]
    assert not any(b.is_checked() for b in boxes.all())
    expect(page.locator("#restoreBtn")).to_be_disabled()

    # Bad prefix blocks the button with an inline message.
    page.check("#fileList input[value='blocks/BlueClose.blk']")
    page.check(f"#fileList input[value='java/src/org/firstinspires/ftc/teamcode/AutoBlue.java']")
    expect(page.locator("#fileCount")).to_have_text("2 of 2 picked")
    page.fill("#restorePrefixInput", "9bad")
    expect(page.locator("#prefixError")).to_be_visible()
    expect(page.locator("#restoreBtn")).to_be_disabled()
    page.fill("#restorePrefixInput", f"Restored_{short}")
    expect(page.locator("#restoreBtn")).to_be_enabled()

    # Restore asks inline first; Cancel sends nothing.
    page.click("#restoreBtn")
    expect(page.locator("#restoreConfirm")).to_be_visible()
    expect(page.locator("#restoreConfirmText")).to_contain_text("Restore 2 files")
    page.click("#restoreCancelBtn")
    expect(page.locator("#restoreConfirm")).to_be_hidden()
    assert hub.snapshot() == before

    page.click("#restoreBtn")
    page.click("#restoreConfirmBtn")
    expect(page.locator("#logConsole")).to_contain_text("Restored 3 files", timeout=20000)
    expect(page.locator("#logConsole")).to_contain_text("Java class names were updated")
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
    deadline = time.time() + 10
    while time.time() < deadline and not helper.lock.locked():
        time.sleep(0.02)
    assert helper.lock.locked(), "sync never started"
    page.close()  # what happens when the student clicks back into the Hub page

    page = open_popup()
    expect(page.locator("#logConsole")).to_contain_text("still running when the popup closed")
    expect(page.locator("#syncBtn .spinner")).to_be_visible()
    expect(page.locator("#syncBtn")).to_be_disabled()
    expect(page.locator("#logConsole")).to_contain_text(
        "Result of the sync started before the popup closed", timeout=20000)
    expect(page.locator("#logConsole")).to_contain_text("Sync complete. Commit")
    expect(page.locator("#syncBtn .spinner")).to_be_hidden()
    assert git(robot_repo, "log", "-1", "--format=%s") == "Closed the popup - tested on bot"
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
    page.select_option("#statusSelect", "untested draft")
    page.fill("#noteInput", "Half typed")
    page.close()
    page = open_popup()
    expect(page.locator("#noteInput")).to_have_value("Half typed")
    expect(page.locator("#statusSelect")).to_have_value("untested draft")
