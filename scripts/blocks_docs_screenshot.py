"""Make docs/images/blocks-docs-page.png: a program's page in blocks-docs/, the way GitHub shows it.

The page is made the way a backup makes it, from a made-up team's robot repo:
some of the FTC SDK's own sample programs, an "Arm Auto" program that calls the
team's Java (@ExportToBlocks), that Java, and a robot configuration. Nothing
comes from a real team. The pictures are drawn with the SDK's real Blocks
editor, from the Blocks .aar on Maven Central.

    python3 scripts/blocks_docs_screenshot.py [--aar Blocks-12.0.0.aar]

Needs Chrome (or Edge, Chromium, Brave), Playwright, the gh CLI (GitHub turns
the Markdown into HTML) and the internet (the .aar, and GitHub's page style).
"""
from __future__ import annotations

import argparse
import functools
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blocks_pictures as bp  # noqa: E402

TOOL_ROOT = Path(__file__).resolve().parent.parent
OUT = TOOL_ROOT / "docs" / "images" / "blocks-docs-page.png"
AAR_URL = "https://repo1.maven.org/maven2/org/firstinspires/ftc/Blocks/12.0.0/Blocks-12.0.0.aar"
CSS_URL = "https://cdnjs.cloudflare.com/ajax/libs/github-markdown-css/5.5.1/github-markdown-light.min.css"
SAMPLES = ("BasicOmniOpMode", "RobotAutoDriveByEncoder", "ConceptAprilTag")
PAGE = "Arm Auto"
PKG = "org/firstinspires/ftc/teamcode"


# --------------------------------------------------------------------------
# The made-up team's robot repo
# --------------------------------------------------------------------------

def java_block(cls: str, method: str, comment: str, args: list[tuple[str, str, str]], note: str = "") -> str:
    """A "call Java method" block, as the editor saves it. args: (label, Java type, number)."""
    types = ",".join(t for _, t, _ in args)
    labels = " ".join(f'argLabel{i}="{label}" argType{i}="{t}" argAuto{i}=""'
                      for i, (label, t, _) in enumerate(args))
    values = "".join(f'<value name="ARG{i}"><shadow type="math_number"><field name="NUM">{n}</field>'
                     f"</shadow></value>" for i, (_, _, n) in enumerate(args))
    # A new block starts with the method's description as its note; a student can change it.
    own = note or comment
    return (f'<block type="misc_callJava_noReturn"><mutation createDropdownFunctionName="" '
            f'methodLookupString="org.firstinspires.ftc.teamcode.{cls} {method}({types}) void" '
            f'fullClassName="org.firstinspires.ftc.teamcode.{cls}" simpleName="{cls}" '
            f'parameterCount="{len(args)}" returnType="void" color="289" heading="call Java method" '
            f'comment="{comment}" tooltip="" accessMethod="callJava" convertReturnValue="" {labels}/>'
            f'<field name="CLASS_NAME">{cls}</field><field name="METHOD_NAME">{method}</field>'
            f'<comment pinned="false" h="80" w="220">{own}</comment>{values}')


def comment_block(text: str) -> str:
    return f'<block type="comment"><field name="COMMENT">{text}</field>'


def chain(*blocks: str) -> str:
    """Stack blocks: each one's <next> holds the rest."""
    out = ""
    for b in reversed(blocks):
        out = b + (f"<next>{out}</next>" if out else "") + "</block>"
    return out


ARM_AUTO = (
    '<xml xmlns="https://developers.google.com/blockly/xml">'
    '<block type="procedures_defnoreturn" deletable="false" x="25" y="25"><field name="NAME">runOpMode</field>'
    '<statement name="STACK">'
    + chain(
        comment_block("Score the preloaded sample: drive to the basket, raise the arm, open the claw."),
        java_block("RobotParts", "init", "Finds the drive motors, the arm and the claw.", []),
        '<block type="linearOpMode_waitForStart">',
        comment_block("Drive to the basket."),
        java_block("RobotParts", "driveForward", "Drives straight at this power for this many seconds.",
                   [("power", "double", "0.5"), ("seconds", "double", "1.2")]),
        java_block("RobotParts", "raiseArm", "Raises the arm to the top and holds it there.",
                   [("power", "double", "0.8")], note="0.8, not 0.5: the arm stalls below 0.6 with a sample."),
        java_block("RobotParts", "openClaw", "Opens the claw to drop what it holds.", []),
    )
    + "</statement></block></xml>"
    "<?xml version='1.0' encoding='UTF-8' standalone='yes' ?>"
    '<Extra><OpModeMeta flavor="AUTONOMOUS" group="Red side" /><Enabled value="true" /></Extra>'
)

ROBOT_PARTS_JAVA = """package org.firstinspires.ftc.teamcode;

import com.qualcomm.robotcore.hardware.DcMotor;
import com.qualcomm.robotcore.hardware.Servo;
import org.firstinspires.ftc.robotcore.external.ExportToBlocks;

/** The robot's parts, for Blocks programs. */
public class RobotParts extends BlocksOpModeCompanion {
    private static DcMotor left, right, arm;
    private static Servo claw;

    @ExportToBlocks(comment = "Finds the drive motors, the arm and the claw.")
    public static void init() {
        left = hardwareMap.get(DcMotor.class, "left_drive");
        right = hardwareMap.get(DcMotor.class, "right_drive");
        arm = hardwareMap.get(DcMotor.class, "arm");
        claw = hardwareMap.get(Servo.class, "claw");
    }

    @ExportToBlocks(comment = "Drives straight at this power for this many seconds.",
                    parameterLabels = {"power", "seconds"})
    public static void driveForward(double power, double seconds) {
        left.setPower(power);
        right.setPower(power);
        linearOpMode.sleep((long) (seconds * 1000));
        left.setPower(0);
        right.setPower(0);
    }

    @ExportToBlocks(comment = "Raises the arm to the top and holds it there.", parameterLabels = {"power"})
    public static void raiseArm(double power) {
        arm.setTargetPosition(1200);
        arm.setMode(DcMotor.RunMode.RUN_TO_POSITION);
        arm.setPower(power);
    }

    @ExportToBlocks(comment = "Opens the claw to drop what it holds.")
    public static void openClaw() {
        claw.setPosition(0.6);
    }
}
"""

ROBOT_XML = """<?xml version='1.0' encoding='UTF-8' standalone='yes' ?>
<Robot type="FirstInspires-FTC">
  <LynxUsbDevice name="Control Hub Portal" serialNumber="(embedded)" parentModuleAddress="173">
    <LynxModule name="Control Hub" port="173">
      <goBILDA5202SeriesMotor name="left_front_drive" port="0" />
      <goBILDA5202SeriesMotor name="left_back_drive" port="1" />
      <goBILDA5202SeriesMotor name="right_front_drive" port="2" />
      <goBILDA5202SeriesMotor name="right_back_drive" port="3" />
      <Servo name="claw" port="0" />
      <LynxEmbeddedIMU name="imu" port="0" bus="0" />
    </LynxModule>
    <LynxModule name="Expansion Hub 2" port="2">
      <goBILDA5202SeriesMotor name="arm" port="0" />
      <goBILDA5202SeriesMotor name="left_drive" port="1" />
      <goBILDA5202SeriesMotor name="right_drive" port="2" />
    </LynxModule>
  </LynxUsbDevice>
  <Webcam name="Webcam 1" serialNumber="DEMO" />
</Robot>
"""


def make_repo(repo: Path, samples: Path) -> None:
    (repo / "blocks").mkdir(parents=True)
    for name in SAMPLES:
        shutil.copy(samples / f"{name}.blk", repo / "blocks" / f"{name}.blk")
    (repo / "blocks" / f"{PAGE}.blk").write_text(ARM_AUTO, encoding="utf-8")
    java = repo / "java" / "src" / PKG
    java.mkdir(parents=True)
    (java / "RobotParts.java").write_text(ROBOT_PARTS_JAVA, encoding="utf-8")
    config = repo / bp.CONFIG_DIR
    config.mkdir()
    (config / "DemoBot.xml").write_text(ROBOT_XML, encoding="utf-8")
    (config / bp.ACTIVE_CONFIG_FILE).write_text("DemoBot\n", encoding="utf-8")


# --------------------------------------------------------------------------
# Drawing with the SDK's editor, then showing the page like GitHub does
# --------------------------------------------------------------------------

def stub_hardware(assets: Path) -> str:
    """Stand-in for a Hub's /hardware: device dropdowns that show the names saved in the programs."""
    code = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in (assets / "blocks").rglob("*.js"))
    used = set(re.findall(r"\b(create[A-Za-z0-9]+Dropdown|get[A-Za-z]+Constant)\(", code))
    defined = set(re.findall(r"function (create[A-Za-z0-9]+Dropdown|get[A-Za-z]+Constant)\b", code))
    lines = ["var allHardwareIdentifiers = []; var AUTO_TRANSITION_OPTIONS = []; var methodLookupStrings = [];",
             "var currentGameName = 'Game'; var currentGameNameNoSpaces = 'Game';",
             "var IDENTIFIERS_USED_PREFIX = '// IDENTIFIERS_USED='; var XML_END_TAG = '</xml>';",
             "var XML_EXTRA_START = \"<?xml version='1.0' encoding='UTF-8' standalone='yes' ?>\";",
             "function __devices() { return createFieldDropdown([['?', '?']]); }"]
    for name in sorted(used - defined):
        lines.append(f"function {name}() {{ return {'0' if name.startswith('get') else '__devices()'}; }}")
    return "\n".join(lines) + "\n"


def serve(folder: Path) -> tuple[ThreadingHTTPServer, int]:
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    handler = functools.partial(Quiet, directory=str(folder))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


def draw(repo: Path, assets: Path, work: Path) -> None:
    (assets / "hardware").write_text(stub_hardware(assets), encoding="utf-8")
    server, port = serve(assets)
    try:
        editor = bp.EditorFiles(work / "cache" / "blocks-editor")
        editor.fetch("127.0.0.1", port)
    finally:
        server.shutdown()
    browser = bp.find_browser()
    if browser is None or browser[0] != "chromium":
        sys.exit("Needs Chrome, Edge, Chromium or Brave.")
    names = sorted(p.stem for p in (repo / "blocks").glob("*.blk"))
    job = bp.Drawer(editor).draw(repo / "blocks", names, browser, work / "cache", 120)
    if job.error or job.errors or len(job.pictures) != len(names):
        sys.exit(f"Drawing failed: {job.error or job.errors}")
    (repo / bp.PICTURES_DIR).mkdir(parents=True, exist_ok=True)
    for name, svg in job.pictures.items():
        (repo / bp.PICTURES_DIR / f"{name}.svg").write_bytes(svg)
    bp.update_docs(repo)


def github_html(markdown: str) -> str:
    """GitHub's own rendering of the Markdown (the same as on github.com)."""
    out = subprocess.run(["gh", "api", "markdown", "--input", "-"], input=json.dumps(
        {"text": markdown, "mode": "gfm"}), capture_output=True, text=True, check=True)
    return out.stdout


def screenshot(repo: Path, browser_path: str) -> None:
    from playwright.sync_api import sync_playwright

    page_md = (repo / bp.DOCS_DIR / bp.page_name(PAGE)).read_text(encoding="utf-8")
    body = github_html(page_md)
    css = urlopen(CSS_URL, timeout=30).read().decode("utf-8")
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css}
      body {{ margin: 0; background: #fff; font-family: -apple-system, Segoe UI, Helvetica, Arial, sans-serif; }}
      .crumbs {{ padding: 14px 24px; font-size: 15px; color: #59636e; border-bottom: 1px solid #d1d9e0; }}
      .crumbs b {{ color: #0969da; font-weight: 600; }}
      .box {{ margin: 16px 24px; border: 1px solid #d1d9e0; border-radius: 6px; }}
      .file {{ padding: 8px 16px; background: #f6f8fa; border-bottom: 1px solid #d1d9e0;
               border-radius: 6px 6px 0 0; font-size: 14px; color: #1f2328; }}
      .markdown-body {{ padding: 24px 32px; }}
      .markdown-body img {{ max-width: 100%; }}
    </style></head><body>
    <div class="crumbs"><b>robot-code</b> / <b>{bp.DOCS_DIR}</b> / {PAGE}.md</div>
    <div class="box"><div class="file">Preview</div><article class="markdown-body">{body}</article></div>
    </body></html>"""
    docs = repo / bp.DOCS_DIR
    (docs / "_page.html").write_text(html, encoding="utf-8")
    server, port = serve(docs)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=browser_path)
            page = b.new_page(viewport={"width": 960, "height": 1000}, device_scale_factor=2)
            page.goto(f"http://127.0.0.1:{port}/_page.html")
            page.wait_for_load_state("networkidle")
            OUT.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(OUT), full_page=True)
            b.close()
    finally:
        server.shutdown()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--aar", help="the SDK's Blocks .aar (downloaded from Maven Central if left out)")
    ap.add_argument("--keep", help="also copy the made-up robot repo here, to look at")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        aar = Path(args.aar) if args.aar else work / "Blocks.aar"
        if not args.aar:
            aar.write_bytes(urlopen(AAR_URL, timeout=60).read())
        with zipfile.ZipFile(aar) as z:
            z.extractall(work / "aar")
        assets = work / "aar" / "assets"
        repo = work / "robot-code"
        make_repo(repo, assets / "blocks" / "samples")
        draw(repo, assets, work)
        screenshot(repo, bp.find_browser()[1])
        if args.keep:
            shutil.copytree(repo, args.keep, dirs_exist_ok=True)
    print(f"Wrote {OUT.relative_to(TOOL_ROOT)}")


if __name__ == "__main__":
    main()
