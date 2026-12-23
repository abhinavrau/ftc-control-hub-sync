"""Retakes the popup pictures in docs/images/ (not a test; skipped unless asked for).

    FTC_SCREENSHOTS=1 python3 -m pytest tests/test_screenshots.py

Uses the same fake Hub, fake Blocks editor and helper as test_extension.py, with the
tutorial's example program, MecanumTeleOp, at 2x scale.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

expect = pytest.importorskip("playwright.sync_api").expect  # like test_extension.py

from conftest import TEAMCODE, git  # noqa: E402
from test_extension import (  # noqa: E402,F401  (fixtures)
    FAKE_EDITOR, OPMODE, browser, ext_id, helper_on_47821, open_popup, playwright_instance, set_token,
    setup_helper_on_47821)

pytestmark = pytest.mark.skipif(not os.environ.get("FTC_SCREENSHOTS"),
                                reason="set FTC_SCREENSHOTS=1 to retake docs/images/")

IMAGES = Path(__file__).resolve().parent.parent / "docs" / "images"
PROGRAM = "MecanumTeleOp"


def shoot(page, name: str) -> None:
    page.wait_for_timeout(400)
    page.locator("body").screenshot(path=str(IMAGES / name), scale="device")


def shoot_part(page, selector: str, name: str, pad: int = 12) -> None:
    """One section of the popup, with a little of the background around it."""
    page.wait_for_timeout(400)
    box = page.locator(selector).bounding_box()
    width = page.evaluate("document.documentElement.scrollWidth")
    clip = {"x": 0, "y": max(0, box["y"] - 4), "width": width, "height": box["height"] + 4 + pad}
    page.screenshot(path=str(IMAGES / name), clip=clip, scale="device", full_page=True)


def test_retake_popup_pictures(helper_on_47821, hub, browser, open_popup, robot_repo):  # noqa: F811
    git(robot_repo, "config", "user.name", "Maya Lee")  # the restore list says who backed up
    hub.set(device_name="12345-RC")  # the robot's name in the pictures: the made-up team's Hub
    helper_on_47821()
    hub.put(f"/sdcard/FIRST/blocks/{PROGRAM}.blk", "<xml>speed 0.8</xml>")
    hub.put(f"/sdcard/FIRST/blocks/{PROGRAM}.js", "// generated")
    hub.put(f"{TEAMCODE}/AutoBlue.java", OPMODE)

    frame = f'<iframe src="/FtcBlocks.html?project={PROGRAM}"></iframe>'
    browser.route("http://192.168.43.1:8080/**", lambda route: route.fulfill(
        status=200, content_type="text/html",
        body=FAKE_EDITOR if "/FtcBlocks.html" in route.request.url.split("?")[0] else frame))
    hub_page = browser.new_page()
    hub_page.goto(f"http://192.168.43.1:8080/?page=FtcBlocks.html?project={PROGRAM}&pop=true")

    page = open_popup()
    page.set_viewport_size({"width": 340, "height": 600})
    set_token(page)
    page.click("#settingsDrawer summary")  # fold More options away again
    expect(page.locator("#connText")).to_have_text(re.compile("^Connected to "), timeout=8000)
    expect(page.locator("#blocksStatus")).to_have_text(f"{PROGRAM}: never backed up", timeout=8000)

    # 1. Ready to back up.
    page.fill("#noteInput", "Mecanum drive with gamepad 1")
    shoot(page, "popup-sync.png")

    # 2. Backed up.
    page.click("#syncBtn")
    expect(page.locator("#resultMsg")).to_contain_text("Backed up at", timeout=20000)
    expect(page.locator("#blocksStatus")).to_contain_text(f"{PROGRAM}: backed up", timeout=8000)
    shoot(page, "popup-synced.png")

    # 3. A second version, then getting the first one back as a dated copy.
    hub.put(f"/sdcard/FIRST/blocks/{PROGRAM}.blk", "<xml>speed 0.5</xml>")
    page.fill("#noteInput", "Slower drive speed for practice")
    page.check("#statusChips input[value='compiles only']", force=True)
    page.click("#syncBtn")
    expect(page.locator("#logConsole")).to_contain_text("Slower drive speed for practice - compiles only (",
                                                         timeout=20000)
    page.evaluate("() => document.getElementById('resultMsg').hidden = true")
    page.click("#tabRestore")
    first = page.locator("#commitSelect option", has_text="Mecanum drive with gamepad 1")
    page.select_option("#commitSelect", first.get_attribute("value"))
    expect(page.locator(f"#fileList input[value='blocks/{PROGRAM}.blk']")).to_be_checked()
    page.click("#restoreBtn")
    expect(page.locator("#restoreConfirm")).to_be_visible()
    page.set_viewport_size({"width": 340, "height": 900})
    page.evaluate("() => window.scrollTo(0, 0)")
    shoot(page, "popup-restore.png")

    # 4. What's under Advanced (restore tab) and More options.
    page.click("#restoreCancelBtn")
    page.click("#restoreAdvanced summary")
    shoot_part(page, "#restoreAdvanced", "popup-advanced.png")
    page.click("#settingsDrawer summary")
    page.check("#pushCheck")
    page.check("#autoWifiCheck")
    page.fill("#hubSsidInput", "FTC-12345-RC")
    page.fill("#internetSsidInput", "SchoolWiFi")
    page.click("#tabBackup")
    page.set_viewport_size({"width": 340, "height": 1400})
    shoot_part(page, "#settingsDrawer", "popup-more-options.png")
    hub_page.close()


def test_retake_setup_page_picture(setup_helper_on_47821, hub, browser, ext_id, tmp_path,  # noqa: F811
                                   monkeypatch):
    gitconfig = tmp_path / "gitconfig"
    gitconfig.write_text("[user]\n\tname = Maya Lee\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(gitconfig))  # whose name setup shows
    home = tmp_path / "robotics"
    for name, remote in (("team-12345-robot-code", "https://github.com/team-12345/team-12345-robot-code.git"),
                         ("science-fair", "")):
        repo = home / name
        repo.mkdir(parents=True)
        git(repo, "init", "-q")
        if remote:
            git(repo, "remote", "add", "origin", remote)
    setup_helper_on_47821(drop=("helper_token", "code_repo_path", "hub_ssid"),
                          repo_search_dirs=[str(home)])
    hub.set(network="FTC-12345-RC")
    page = browser.new_page()
    page.set_viewport_size({"width": 640, "height": 900})
    page.goto(f"chrome-extension://{ext_id}/onboarding.html")
    expect(page.locator("#setupForm")).to_be_visible()
    # Show the folders the way a student's laptop would, not pytest's temp folder.
    page.evaluate("""prefix => { for (const n of document.querySelectorAll('.repo-where'))
        n.textContent = n.textContent.replace(prefix, '~/robotics'); }""", str(home))
    page.fill("#internetSsidInput", "SchoolWiFi")
    shoot(page, "setup-page.png")


def test_retake_wifi_steps_picture(helper_on_47821, hub, robot_repo, open_popup):  # noqa: F811
    helper_on_47821()
    hub.set(wifi_delay_s=4, device_name="12345-RC")
    page = open_popup()
    page.set_viewport_size({"width": 340, "height": 600})
    set_token(page)
    page.check("#autoWifiCheck")
    page.fill("#hubSsidInput", "FTC-12345-RC")
    page.fill("#internetSsidInput", "SchoolWiFi")
    page.click("#settingsDrawer summary")  # fold More options away again
    page.click("#tabRestore")
    hub.set(hub_ssid="FTC-12345-RC")
    page.click("#getTeamBtn")
    expect(page.locator("#pullSteps li.now")).to_have_text("Switching to Internet Wi-Fi...", timeout=5000)
    page.wait_for_timeout(300)
    bottom = page.locator("#pullSteps").bounding_box()
    width = page.evaluate("document.documentElement.scrollWidth")
    page.screenshot(path=str(IMAGES / "popup-wifi-steps.png"), scale="device",
                    clip={"x": 0, "y": 0, "width": width, "height": bottom["y"] + bottom["height"] + 12})
