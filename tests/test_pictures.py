"""Pictures of Blocks programs (blocks-pictures/*.svg, or .webp/.png) and BLOCKS.md.

Most tests draw with a fake Blockly (tests/fake_editor) served by FakeHub's
port 8080, in a real headless Chrome or Chromium. One test draws with the
real FTC Blocks editor files when FTC_BLOCKS_AAR points at the SDK's
Blocks-<version>.aar (from Maven Central, org.firstinspires.ftc:Blocks).
"""
from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import zipfile
from pathlib import Path

import pytest

from conftest import TEAMCODE, git

import blocks_pictures as bp

FAKE_EDITOR = Path(__file__).resolve().parent / "fake_editor"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
SVG_START = b"<svg"


def chrome_path() -> str | None:
    exe = os.environ.get("FTC_CHROMIUM_PATH")
    if exe:
        return exe
    found = bp.find_browser()  # the same search the helper does (macOS and Windows install paths too)
    return found[1] if found and found[0] == "chromium" else None


needs_chrome = pytest.mark.skipif(chrome_path() is None,
                                  reason="no Chrome or Chromium (set FTC_CHROMIUM_PATH)")


def blk(*blocks: str, flavor: str = "TELEOP", group: str = "", enabled: bool = True,
        fail: bool = False) -> str:
    attr = ' fail="yes"' if fail else ""
    return (f'<xml xmlns="https://developers.google.com/blockly/xml"{attr}>' + "".join(blocks) + "</xml>"
            "<?xml version='1.0' encoding='UTF-8' standalone='yes' ?>"
            f'<Extra><OpModeMeta flavor="{flavor}" group="{group}" />'
            f'<Enabled value="{"true" if enabled else "false"}" /></Extra>')


def motor_block(identifier: str = "armAsDcMotor") -> str:
    return (f'<block type="dcMotor_setProperty_Number"><field name="IDENTIFIER">{identifier}</field>'
            '<field name="PROP">Power</field></block>')


def comment_block(text: str) -> str:
    return f'<block type="comment"><field name="COMMENT">{text}</field></block>'


def tracked(repo: Path) -> list[str]:
    return git(repo, "ls-files").splitlines()


@pytest.fixture
def pictures_on(start_helper, hub):
    """A helper with pictures on, drawing in headless Chrome, and a Hub that serves the fake editor."""
    shutil.copytree(FAKE_EDITOR, hub.web)
    client, helper = start_helper(blocks_pictures=True, picture_browser=chrome_path() or "",
                                  picture_timeout_s=60)
    return client, helper


# --------------------------------------------------------------------------
# Units
# --------------------------------------------------------------------------

def test_editor_file_list_reads_tags_and_the_script_array():
    page = (FAKE_EDITOR / "FtcBlocks.html").read_text()
    scripts, styles = bp.editor_file_list(page)
    assert scripts == ["blockly/blockly_compressed.js", "blocks/missing_on_this_hub.js"]
    assert styles == ["css/blocks_common.css"]  # .less and the websocket script are left out


def test_editor_file_list_drops_unsafe_paths():
    page = '"../../etc/x.js" "/js/util.js" "js/util.js" "http://evil/x.js" "blocks/a.js"'
    scripts, _ = bp.editor_file_list(page)
    assert scripts == ["js/util.js", "blocks/a.js"]


def test_find_browser_per_os():
    have = {r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            "/Applications/Firefox.app/Contents/MacOS/firefox"}
    env = {"PROGRAMFILES": r"C:\Program Files", "HOME": "/Users/maya"}
    assert bp.find_browser(plat="win32", env=env, exists=have.__contains__, which=lambda n: None) == (
        "chromium", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")
    assert bp.find_browser(plat="darwin", env=env, exists=have.__contains__, which=lambda n: None) == (
        "firefox", "/Applications/Firefox.app/Contents/MacOS/firefox")
    linux = {"firefox": "/usr/bin/firefox", "chromium-browser": "/usr/bin/chromium-browser"}
    assert bp.find_browser(plat="linux", env={}, exists=lambda p: False, which=linux.get) == (
        "chromium", "/usr/bin/chromium-browser")
    assert bp.find_browser(plat="linux", env={}, exists=lambda p: False,
                           which={"firefox": "/usr/bin/firefox"}.get) == ("firefox", "/usr/bin/firefox")
    assert bp.find_browser(plat="linux", env={}, exists=lambda p: False, which=lambda n: None) is None
    assert bp.find_browser("/opt/ff/firefox", exists=lambda p: True) == ("firefox", "/opt/ff/firefox")


def test_firefox_and_chrome_commands(tmp_path):
    ff = bp.browser_command("firefox", "/usr/bin/firefox", "http://127.0.0.1:1/draw/x/", tmp_path)
    assert ff[:2] == ["/usr/bin/firefox", "--headless"] and "--profile" in ff
    ch = bp.browser_command("chromium", "/usr/bin/chrome", "http://127.0.0.1:1/draw/x/", tmp_path)
    assert "--headless=new" in ch and f"--user-data-dir={tmp_path}" in ch and ch[-1].endswith("/draw/x/")


def test_read_program_collects_devices_functions_and_notes():
    text = blk(
        comment_block("Drive with the left stick"),
        '<block type="procedures_defnoreturn"><field name="NAME">raiseArm</field>'
        '<comment pinned="false" h="80" w="160">Lifts the arm to the top</comment>'
        + motor_block("armAsDcMotor") + motor_block("armAsDcMotor") + motor_block("clawAsServo") + "</block>",
        '<block type="gamepad_getProperty_Boolean"><field name="IDENTIFIER">gamepad1</field></block>',
        flavor="AUTONOMOUS", group="Red side", enabled=False)
    info = bp.read_program("Auto Red", text)
    assert info.flavor == "AUTONOMOUS" and info.group == "Red side" and info.enabled is False
    assert info.devices == [("arm", "DcMotor"), ("claw", "Servo")]  # gamepads aren't devices
    assert info.functions == ["raiseArm"]
    assert info.notes == ["Drive with the left stick", "Lifts the arm to the top"]


def test_read_program_finds_webcams_in_shadow_blocks():
    text = blk('<block type="visionPortalBuilder_setCamera"><value name="CAMERA">'
               '<shadow type="navigation_webcamName"><field name="WEBCAM_NAME">Webcam 1</field></shadow>'
               '</value></block>')
    assert bp.read_program("Tags", text).devices == [("Webcam 1", "WebcamName")]


def test_blocks_index_matches_devices_the_way_blocks_names_them(tmp_path):
    """Blocks drops spaces from configured names, and the hubs are devices too."""
    (tmp_path / "blocks").mkdir()
    (tmp_path / "blocks" / "A.blk").write_text(blk(
        motor_block("frontleftAsDcMotor"), motor_block("ControlHubAsVoltageSensor"),
        motor_block("ghostAsDcMotor")))
    (tmp_path / bp.CONFIG_DIR).mkdir()
    (tmp_path / bp.CONFIG_DIR / "Bot.xml").write_text(
        '<Robot type="FirstInspires-FTC"><LynxUsbDevice name="Portal"><LynxModule name="Control Hub" port="173">'
        '<goBILDA5202SeriesMotor name="front left" port="0" /></LynxModule></LynxUsbDevice></Robot>')
    (tmp_path / bp.CONFIG_DIR / bp.ACTIVE_CONFIG_FILE).write_text("Bot\n")
    devices = next(line for line in bp.blocks_index(tmp_path).splitlines() if line.startswith("**Devices:**"))
    assert devices == ("**Devices:** `ControlHub` (VoltageSensor), `frontleft` (DcMotor), "
                       "`ghost` (DcMotor) ⚠️ not in the active configuration")


def test_blocks_index_links_repeated_names_and_escapes_config_names(tmp_path):
    (tmp_path / "blocks").mkdir()
    for name in ("Two spaces", "Blocks programs", "Two  spaces"):
        (tmp_path / "blocks" / f"{name}.blk").write_text(blk(motor_block()))
    (tmp_path / bp.CONFIG_DIR).mkdir()
    (tmp_path / bp.CONFIG_DIR / "A<b>&.xml").write_text(
        '<Robot><LynxModule name="Control Hub"><Servo name="a|b" port="0" /></LynxModule></Robot>')
    page = bp.blocks_index(tmp_path)
    links = re.findall(r"\]\(#([^)]+)\)", page)
    # GitHub numbers repeated headings; the page title "Blocks programs" comes first.
    assert links == ["blocks-programs-1", "two-spaces", "two-spaces-1"]
    assert "<summary>A&lt;b&gt;&amp; (not active)</summary>" in page
    assert "| `a\\|b` |" in page


def test_read_program_refuses_entities():
    info = bp.read_program("X", '<!DOCTYPE x [<!ENTITY a "b">]><xml>&a;</xml>')
    assert info.readable is False


def test_blocks_index(tmp_path):
    (tmp_path / "blocks").mkdir()
    (tmp_path / "blocks" / "Tele Op#1.blk").write_text(
        blk(comment_block("Use *gamepad* &lt;b&gt;1&lt;/b&gt; [x](http://evil)"), motor_block()))
    (tmp_path / "blocks" / "Broken.blk").write_text("<xml><block")
    (tmp_path / bp.PICTURES_DIR).mkdir()
    (tmp_path / bp.PICTURES_DIR / "Tele Op#1.png").write_bytes(PNG_MAGIC)
    page = bp.blocks_index(tmp_path)
    assert page.startswith("# Blocks programs\n")
    assert "| [Tele Op#1](#tele-op1) | TeleOp | - | Yes |" in page
    assert "![Blocks for Tele Op#1](blocks-pictures/Tele%20Op%231.png)" in page
    assert "**Devices:** `arm` (DcMotor)" in page
    assert "- Use \\*gamepad\\* \\<b\\>1\\</b\\> \\[x\\](http://evil)" in page
    broken = page.split("## Broken", 1)[1].split("## ", 1)[0]
    assert "couldn't read" in broken and "No picture yet" in broken
    assert bp.blocks_index(tmp_path / "nothing") is None


def test_config_checks_picture_keys(make_config):
    import local_helper as lh
    cfg = lh.build_config(make_config())
    assert cfg["cache_dir"].name == "cache"
    assert cfg["picture_format"] == "svg"
    for key, bad in (("blocks_pictures", "yes"), ("picture_timeout_s", -1), ("picture_browser", 3),
                     ("picture_format", "gif")):
        with pytest.raises(lh.ConfigError):
            lh.build_config(make_config(**{key: bad}))
    robot = Path(make_config()["code_repo_path"])
    with pytest.raises(lh.ConfigError, match="cache_dir"):
        lh.build_config(make_config(cache_dir=str(robot / "cache")))


# --------------------------------------------------------------------------
# Drawing during a backup
# --------------------------------------------------------------------------

@needs_chrome
def test_backup_draws_pictures_and_writes_blocks_md(pictures_on, hub, robot_repo):
    client, helper = pictures_on
    hub.put("/sdcard/FIRST/blocks/Arm Test.blk", blk(comment_block("Hold A to raise"), motor_block()))
    hub.put("/sdcard/FIRST/blocks/Arm Test.js", "// js")
    hub.put("/sdcard/FIRST/blocks/Drive.blk", blk(motor_block("leftAsDcMotor"), flavor="AUTONOMOUS"))
    hub.put(f"{TEAMCODE}/A.java", "class A {}")
    status, payload = client.sync()
    assert status == 200, payload
    assert payload["committed"] is True
    assert sorted(payload["pictures"]["drawn"]) == ["Arm Test", "Drive"], payload["pictures"]
    assert payload["pictures"]["failed"] == {} and payload["pictures"]["skipped"] is None
    files = tracked(robot_repo)
    assert {"BLOCKS.md", "blocks-pictures/Arm Test.svg", "blocks-pictures/Drive.svg"} <= set(files)
    svg = (robot_repo / "blocks-pictures" / "Arm Test.svg").read_text()
    assert svg.startswith("<svg") and "Hold A to raise" in svg
    page = (robot_repo / "BLOCKS.md").read_text()
    assert "![Blocks for Arm Test](blocks-pictures/Arm%20Test.svg)" in page
    assert "- Hold A to raise" in page
    assert "hardware" in hub.http_log and "FtcBlocks.html" in hub.http_log
    assert "blockly/blockly_compressed.js" in hub.http_log
    # Restore still offers only programs and Java, never pictures.
    status, listing = client.get(f"/commits/{payload['commitHash']}/files")
    assert all(f["path"].startswith(("blocks/", "java/")) for f in listing["files"])

    # Nothing changed: nothing is drawn and nothing is committed.
    hub.http_log.clear()
    status, payload = client.sync()
    assert status == 200 and payload["committed"] is False
    assert payload["pictures"]["drawn"] == []
    # The editor files are copied once per helper run.
    assert [p for p in hub.http_log if p != "get_config_name"] == ["hardware"]

    # One program changes: only it is drawn again. A deleted program loses its picture.
    hub.put("/sdcard/FIRST/blocks/Drive.blk", blk(motor_block("rightAsDcMotor")))
    hub.remove("/sdcard/FIRST/blocks/Arm Test.blk")
    hub.remove("/sdcard/FIRST/blocks/Arm Test.js")
    status, payload = client.sync()
    assert status == 200 and payload["pictures"]["drawn"] == ["Drive"]
    files = tracked(robot_repo)
    assert "blocks-pictures/Arm Test.svg" not in files and "blocks-pictures/Drive.svg" in files
    assert "Arm Test" not in (robot_repo / "BLOCKS.md").read_text()


@needs_chrome
def test_other_picture_formats_and_switching_between_them(pictures_on, hub, robot_repo):
    client, helper = pictures_on
    helper.cfg["picture_format"] = "png"
    hub.put("/sdcard/FIRST/blocks/A.blk", blk(motor_block()))
    assert client.sync()[1]["pictures"]["drawn"] == ["A"]
    assert (robot_repo / "blocks-pictures" / "A.png").read_bytes().startswith(PNG_MAGIC)
    # The team changes picture_format: the old picture is replaced, though A didn't change.
    helper.cfg["picture_format"] = "webp"
    status, payload = client.sync()
    assert status == 200 and payload["pictures"]["drawn"] == ["A"], payload["pictures"]
    webp = (robot_repo / "blocks-pictures" / "A.webp").read_bytes()
    assert webp[:4] == b"RIFF" and webp[8:12] == b"WEBP"
    files = tracked(robot_repo)
    assert "blocks-pictures/A.webp" in files and "blocks-pictures/A.png" not in files
    assert "(blocks-pictures/A.webp)" in (robot_repo / "BLOCKS.md").read_text()


@needs_chrome
def test_one_program_failing_to_draw_keeps_the_others(pictures_on, hub, robot_repo):
    client, _ = pictures_on
    hub.put("/sdcard/FIRST/blocks/Good.blk", blk(motor_block()))
    hub.put("/sdcard/FIRST/blocks/Bad.blk", blk(motor_block(), fail=True))
    status, payload = client.sync()
    assert status == 200 and payload["committed"] is True
    assert payload["pictures"]["drawn"] == ["Good"]
    assert "fake load failure" in payload["pictures"]["failed"]["Bad"]
    assert "No picture yet" in (robot_repo / "BLOCKS.md").read_text().split("## Bad", 1)[1]
    # The missing picture is tried again next time.
    hub.put("/sdcard/FIRST/blocks/Bad.blk", blk(motor_block()))
    status, payload = client.sync()
    assert payload["pictures"]["drawn"] == ["Bad"]


@needs_chrome
def test_a_changed_program_that_fails_to_draw_loses_its_old_picture(pictures_on, hub, robot_repo):
    client, _ = pictures_on
    hub.put("/sdcard/FIRST/blocks/A.blk", blk(motor_block()))
    assert client.sync()[1]["pictures"]["drawn"] == ["A"]
    hub.put("/sdcard/FIRST/blocks/A.blk", blk(motor_block("liftAsDcMotor"), fail=True))
    status, payload = client.sync()
    assert status == 200 and payload["committed"] is True and "A" in payload["pictures"]["failed"], payload["pictures"]
    assert "blocks-pictures/A.svg" not in tracked(robot_repo)  # not a picture of the old code
    assert "No picture yet" in (robot_repo / "BLOCKS.md").read_text()


@needs_chrome
def test_one_program_backup_draws_only_that_program(pictures_on, hub, robot_repo):
    client, _ = pictures_on
    hub.put("/sdcard/FIRST/blocks/A.blk", blk(motor_block()))
    hub.put("/sdcard/FIRST/blocks/B.blk", blk(motor_block()))
    status, payload = client.sync(blocksPrograms=["A"])
    assert status == 200 and payload["pictures"]["drawn"] == ["A"], payload["pictures"]
    assert "blocks-pictures/B.svg" not in tracked(robot_repo)


def test_backup_without_editor_files_still_succeeds(start_helper, hub, robot_repo):
    # The Hub serves nothing on port 8080 and nothing is cached: no pictures, backup still fine.
    client, _ = start_helper(blocks_pictures=True, picture_browser=shutil.which("git"))
    hub.put("/sdcard/FIRST/blocks/A.blk", blk(motor_block()))
    status, payload = client.sync()
    assert status == 200 and payload["committed"] is True
    assert "haven't been copied" in payload["pictures"]["skipped"]
    assert "BLOCKS.md" in tracked(robot_repo)
    assert not any(f.startswith("blocks-pictures/") for f in tracked(robot_repo))


def test_backup_without_a_browser_still_succeeds(start_helper, hub, robot_repo):
    client, _ = start_helper(blocks_pictures=True, picture_browser="/nowhere/chrome")
    hub.put("/sdcard/FIRST/blocks/A.blk", blk(motor_block()))
    status, payload = client.sync()
    assert status == 200 and payload["committed"] is True
    assert "No Chrome" in payload["pictures"]["skipped"]


def test_a_bad_reply_from_the_hub_web_server_doesnt_fail_the_backup(start_helper, hub, robot_repo):
    client, helper = start_helper(blocks_pictures=True, picture_browser=shutil.which("git"))

    def broken(*args, **kwargs):
        raise http.client.IncompleteRead(b"partial")  # not an OSError

    helper.editor.fetch = broken
    hub.put("/sdcard/FIRST/blocks/A.blk", blk(motor_block()))
    status, payload = client.sync()
    assert status == 200 and payload["committed"] is True, payload


def test_a_partial_editor_copy_keeps_the_old_one(start_helper, hub):
    _, helper = start_helper(blocks_pictures=True)
    shutil.copytree(FAKE_EDITOR, hub.web)
    helper.editor.fetch("127.0.0.1", hub.port)
    good = helper.editor.manifest()
    helper.editor.refreshed = False

    real_urlopen = bp.urlopen

    def flaky(req, timeout=None):
        if req.full_url.endswith("blockly_compressed.js"):
            raise http.client.IncompleteRead(b"partial")
        return real_urlopen(req, timeout=timeout)

    bp.urlopen = flaky
    try:
        with pytest.raises(http.client.IncompleteRead):
            helper.editor.fetch("127.0.0.1", hub.port)
    finally:
        bp.urlopen = real_urlopen
    assert helper.editor.manifest() == good
    assert helper.editor.file("blockly/blockly_compressed.js") is not None


def test_outputs_the_team_ignores_dont_fail_the_backup(start_helper, hub, robot_repo):
    (robot_repo / ".gitignore").write_text("BLOCKS.md\nrobot-config/\n")
    git(robot_repo, "add", ".gitignore")
    git(robot_repo, "commit", "-q", "-m", "ignore")
    client, _ = start_helper(blocks_pictures=True, robot_config=True, picture_browser="/nowhere/chrome")
    hub.put("/sdcard/FIRST/MyBot.xml", ROBOT_XML)
    hub.put("/sdcard/FIRST/blocks/A.blk", blk(motor_block()))
    status, payload = client.sync()
    assert status == 200 and payload["committed"] is True, payload
    files = tracked(robot_repo)
    assert "blocks/A.blk" in files and "BLOCKS.md" not in files
    assert not any(f.startswith("robot-config/") for f in files)


def test_pictures_off_leaves_the_repo_alone(client, hub, robot_repo):
    hub.put("/sdcard/FIRST/blocks/A.blk", blk(motor_block()))
    status, payload = client.sync()
    assert status == 200 and payload["pictures"] is None
    assert "BLOCKS.md" not in tracked(robot_repo)


# --------------------------------------------------------------------------
# Robot configurations
# --------------------------------------------------------------------------

ROBOT_XML = """<?xml version='1.0' encoding='UTF-8' standalone='yes' ?>
<Robot type="FirstInspires-FTC">
  <LynxUsbDevice name="Control Hub Portal" serialNumber="(embedded)" parentModuleAddress="173">
    <LynxModule name="Control Hub" port="173">
      <goBILDA5202SeriesMotor name="arm" port="0" />
      <Servo name="claw" port="2" />
      <LynxEmbeddedIMU name="imu" port="0" bus="0" />
    </LynxModule>
    <LynxModule name="Expansion Hub 2" port="2">
      <goBILDA5202SeriesMotor name="lift" port="1" />
    </LynxModule>
  </LynxUsbDevice>
  <Webcam name="Webcam 1" serialNumber="ABC123" />
</Robot>
"""


def test_read_robot_config(tmp_path):
    (tmp_path / "MyBot.xml").write_text(ROBOT_XML)
    cfg = bp.read_robot_config(tmp_path / "MyBot.xml")
    assert cfg.name == "MyBot"
    assert cfg.devices == [("arm", "goBILDA5202SeriesMotor", "Control Hub", "0"),
                           ("claw", "Servo", "Control Hub", "2"),
                           ("imu", "LynxEmbeddedIMU", "Control Hub", "I2C bus 0"),
                           ("lift", "goBILDA5202SeriesMotor", "Expansion Hub 2", "1"),
                           ("Webcam 1", "Webcam", "", "")]
    (tmp_path / "other.xml").write_text("<Calibrations/>")
    assert bp.read_robot_config(tmp_path / "other.xml") is None


def test_backup_keeps_robot_configurations(start_helper, hub, robot_repo):
    client, _ = start_helper(robot_config=True, blocks_pictures=True, picture_browser="/nowhere/chrome")
    hub.web.mkdir()
    (hub.web / "get_config_name").write_text("MyBot")
    hub.put("/sdcard/FIRST/MyBot.xml", ROBOT_XML)
    hub.put("/sdcard/FIRST/OldBot.xml", ROBOT_XML.replace('"arm"', '"oldArm"'))
    hub.put("/sdcard/FIRST/webcamcalibrations.xml", "<Calibrations/>")
    hub.put("/sdcard/FIRST/blocks/A.blk", blk(motor_block("armAsDcMotor"), motor_block("wristAsServo")))
    status, payload = client.sync()
    assert status == 200 and payload["committed"] is True, payload
    files = tracked(robot_repo)
    assert {"robot-config/MyBot.xml", "robot-config/OldBot.xml", "robot-config/active-config.txt"} <= set(files)
    assert "robot-config/webcamcalibrations.xml" not in files
    page = (robot_repo / "BLOCKS.md").read_text()
    assert "The Hub's active configuration is **MyBot**" in page
    assert "| `lift` | goBILDA5202SeriesMotor | Expansion Hub 2 | 1 |" in page
    assert "<details><summary>OldBot (not active)</summary>" in page
    assert "`arm` (DcMotor), `wrist` (Servo) ⚠️ not in the active configuration" in page

    # A configuration deleted on the Hub is deleted in the next backup.
    hub.remove("/sdcard/FIRST/OldBot.xml")
    status, payload = client.sync()
    assert status == 200 and payload["committed"] is True
    assert "robot-config/OldBot.xml" not in tracked(robot_repo)


def test_an_odd_xml_file_on_the_hub_doesnt_fail_the_backup(start_helper, hub, robot_repo):
    client, _ = start_helper(robot_config=True)
    hub.put("/sdcard/FIRST/MyBot.xml", ROBOT_XML)
    hub.put("/sdcard/FIRST/Odd.xml", '<?xml version="1.0" encoding="bogus"?><Robot/>')  # LookupError
    hub.put("/sdcard/FIRST/blocks/A.blk", blk(motor_block()))
    status, payload = client.sync()
    assert status == 200 and payload["committed"] is True, payload
    files = tracked(robot_repo)
    assert "robot-config/MyBot.xml" in files and "robot-config/Odd.xml" not in files


def test_robot_config_off(start_helper, hub, robot_repo):
    client, _ = start_helper(robot_config=False)
    hub.put("/sdcard/FIRST/MyBot.xml", ROBOT_XML)
    hub.put("/sdcard/FIRST/blocks/A.blk", blk(motor_block()))
    assert client.sync()[0] == 200
    assert not any(f.startswith("robot-config/") for f in tracked(robot_repo))


# --------------------------------------------------------------------------
# The drawing page and its routes
# --------------------------------------------------------------------------

def raw(port: int, method: str, path: str, body: bytes = b"", headers: dict | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    conn.request(method, path, body=body or None, headers=headers or {})
    resp = conn.getresponse()
    data = resp.read()
    conn.close()
    return resp.status, data


def test_draw_routes_need_a_live_job_and_their_own_origin(start_helper, tmp_path):
    client, helper = start_helper(blocks_pictures=True)
    port = helper.drawer.start()
    try:
        assert port != client.port
        assert raw(port, "GET", "/draw/nosuchjobnosuchjobnosuch/")[0] == 404
        job = bp.DrawJob(blocks_dir=tmp_path, names=["A"])
        helper.drawer.jobs["j" * 30] = job
        (tmp_path / "A.blk").write_text("<xml/>")
        assert json.loads(raw(port, "GET", f"/draw/{'j' * 30}/list.json")[1]) == {"names": ["A"], "format": "svg"}
        assert raw(port, "GET", f"/draw/{'j' * 30}/blk/A")[1] == b"<xml/>"
        assert raw(port, "GET", f"/draw/{'j' * 30}/blk/B")[0] == 404
        assert raw(port, "GET", f"/draw/{'j' * 30}/hub/../../config.local.json")[0] == 404
        assert raw(port, "GET", f"/draw/{'j' * 30}/hub/%2e%2e/%2e%2e/config.local.json")[0] == 404
        evil = {"Origin": "http://evil.example"}
        assert raw(port, "POST", f"/draw/{'j' * 30}/picture/A", b"<svg/>", evil)[0] == 403
        assert raw(port, "GET", f"/draw/{'j' * 30}/list.json", headers={"Host": f"evil.example:{port}"})[0] == 403
        assert raw(port, "POST", f"/draw/{'j' * 30}/picture/A", PNG_MAGIC)[0] == 400  # not the job's format
        own = {"Origin": f"http://127.0.0.1:{port}"}
        assert raw(port, "POST", f"/draw/{'j' * 30}/picture/A", b"<svg/>", own)[0] == 204
        assert job.pictures == {"A": b"<svg/>"}
        # The helper's own server has no drawing routes, and the drawing page's origin
        # (code copied from the Hub runs there) can't read or use the helper's endpoints.
        assert raw(client.port, "GET", f"/draw/{'j' * 30}/list.json")[0] == 404
        assert raw(client.port, "GET", "/commits", headers=own)[0] == 403
        assert raw(client.port, "GET", "/status", headers=own)[0] == 403
        assert raw(client.port, "POST", "/sync", b"{}", {**own, "X-FTC-Token": "t" * 32})[0] == 403
    finally:
        helper.drawer.stop()


def test_drawing_page_shows_saved_names_for_missing_devices(start_helper, hub, tmp_path):
    """A device the Hub's configuration doesn't have must not show as some other device."""
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    client, helper = start_helper(blocks_pictures=True)
    shutil.copytree(FAKE_EDITOR, hub.web)
    helper.editor.fetch("127.0.0.1", hub.port)
    (tmp_path / "A.blk").write_text(blk(motor_block("armAsDcMotor"), motor_block("liftAsDcMotor"),
                                        motor_block("clawAsServo")))
    job = bp.DrawJob(blocks_dir=tmp_path, names=["A"])
    helper.drawer.jobs["k" * 30] = job
    kwargs = {"executable_path": os.environ["FTC_CHROMIUM_PATH"]} if os.environ.get("FTC_CHROMIUM_PATH") else {}
    with sync_playwright() as p:
        browser = p.chromium.launch(**kwargs)
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{helper.drawer.start()}/draw/{'k' * 30}/")
        assert job.done.wait(30)
        drawn = page.evaluate("window.FAKE_DRAWN")
        browser.close()
    helper.drawer.stop()
    # "arm" is in the configuration; "lift" isn't, so its saved name shows, not "arm".
    # No servo is configured at all, so the editor's text field would show "clawAsServo".
    assert drawn == ["dcMotor_setProperty_Number arm Power", "dcMotor_setProperty_Number lift Power",
                     "dcMotor_setProperty_Number claw Power"]
    assert job.pictures["A"].startswith(SVG_START)


# --------------------------------------------------------------------------
# The real FTC Blocks editor files (optional)
# --------------------------------------------------------------------------

def stub_hardware(assets: Path) -> str:
    """Stand-in for a Hub's /hardware: every device dropdown accepts any name."""
    code = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in (assets / "blocks").rglob("*.js"))
    used = set(re.findall(r"\b(create[A-Za-z0-9]+Dropdown|get[A-Za-z]+Constant)\(", code))
    defined = set(re.findall(r"function (create[A-Za-z0-9]+Dropdown|get[A-Za-z]+Constant)\b", code))
    lines = ["var allHardwareIdentifiers = []; var AUTO_TRANSITION_OPTIONS = []; var methodLookupStrings = [];",
             "var currentGameName = 'Game'; var currentGameNameNoSpaces = 'Game';",
             "var IDENTIFIERS_USED_PREFIX = '// IDENTIFIERS_USED='; var XML_END_TAG = '</xml>';",
             "var XML_EXTRA_START = \"<?xml version='1.0' encoding='UTF-8' standalone='yes' ?>\";",
             "function __fakeDevices() { return createFieldDropdown([['frontLeft', 'frontLeftAsDcMotor']]); }"]
    for name in sorted(used - defined):
        lines.append(f"function {name}() {{ return {'0' if name.startswith('get') else '__fakeDevices()'}; }}")
    return "\n".join(lines) + "\n"


@needs_chrome
@pytest.mark.skipif(not os.environ.get("FTC_BLOCKS_AAR"), reason="set FTC_BLOCKS_AAR to the SDK's Blocks .aar")
def test_real_blocks_editor_draws_sdk_samples(start_helper, hub, robot_repo, tmp_path):
    with zipfile.ZipFile(os.environ["FTC_BLOCKS_AAR"]) as z:
        z.extractall(tmp_path / "aar")
    assets = tmp_path / "aar" / "assets"
    shutil.copytree(assets, hub.web)
    (hub.web / "hardware").write_text(stub_hardware(assets))
    samples = assets / "blocks" / "samples"
    for name in ("BasicOmniOpMode", "ConceptAprilTag"):
        hub.put(f"/sdcard/FIRST/blocks/{name}.blk", (samples / f"{name}.blk").read_bytes())
    client, _ = start_helper(blocks_pictures=True, picture_browser=chrome_path(), picture_timeout_s=120)
    status, payload = client.sync()
    assert status == 200, payload
    assert sorted(payload["pictures"]["drawn"]) == ["BasicOmniOpMode", "ConceptAprilTag"], payload["pictures"]
    svg = (robot_repo / "blocks-pictures" / "BasicOmniOpMode.svg").read_bytes()
    assert svg.startswith(SVG_START) and len(svg) > 20_000
    out = os.environ.get("FTC_PICTURES_OUT")
    if out:  # keep the pictures to look at
        shutil.copytree(robot_repo / "blocks-pictures", out, dirs_exist_ok=True)
        shutil.copy(robot_repo / "BLOCKS.md", out)
