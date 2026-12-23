"""Build the README diagrams in docs/diagrams/ as self-contained SVG files.

Every diagram is drawn here by hand in the Salsanator colors (docs/brand.md).
The two brand fonts are cut down to just the letters each diagram uses and
embedded as base64, so the SVGs look the same on GitHub (which shows them as
images and can't load outside fonts) as they do in a browser.

    python3 -m pip install fonttools brotli
    python3 scripts/make_diagrams.py

Change a sentence below and run it again to rebuild all of them.
"""

import base64
import io
import math
import re
from html import escape
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "extension" / "fonts"
OUT = ROOT / "docs" / "diagrams"

TACO, SALSA, GUAC = "#F6B93B", "#C9372C", "#2F7D32"
CHROME, CHAR, CREMA = "#AEB8C1", "#2B1B12", "#FFF4E0"
MUTED, SKY, SKIN = "#6B5444", "#DDEBF6", "#F3D2B0"
GREEN_BG, YELLOW_BG, RED_BG = "#E6F2E4", "#FFE9B8", "#FBE3DF"

PEPPER = ('<path d="M6 21 C3 21 2 18 4 16 C8 12 11 8 13 6 C15 4 19 5 19 8 '
          'C19 14 12 21 6 21 Z" fill="{f}"/><path d="M16.5 5.5 C16.5 3.5 '
          '17.5 2.5 19.5 2" fill="none" stroke="{f}" stroke-width="2.4" '
          'stroke-linecap="round"/>')

_logo = (ROOT / "extension" / "icons" / "logo.svg").read_text()
LOGO = _logo[_logo.index(">") + 1:_logo.rindex("</svg>")]


# ---------------------------------------------------------------- basics

def text(x, y, s, font="nun", size=16, fill=CHAR, anchor="middle", lh=1.3):
    """One or more lines of text ("\n" splits lines), first baseline at y."""
    out = []
    for i, line in enumerate(s.split("\n")):
        out.append(f'<text x="{x}" y="{y + i * size * lh:.1f}" class="{font}" '
                   f'font-size="{size}" fill="{fill}" text-anchor="{anchor}">'
                   f'{escape(line, quote=False)}</text>')
    return "".join(out)


def card(x, y, w, h, fill="#fff", stroke=CHAR, rx=24, shadow=True):
    s = ""
    if shadow:
        s += (f'<rect x="{x + 6}" y="{y + 7}" width="{w}" height="{h}" '
              f'rx="{rx}" fill="{CHAR}" opacity="0.12"/>')
    return s + (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="3"/>')


def badge(cx, cy, label, fill=TACO):
    return (f'<circle cx="{cx}" cy="{cy}" r="19" fill="{fill}" stroke="{CHAR}" '
            f'stroke-width="3"/>' + text(cx, cy + 7, label, "fred", 21))


def head(x, y, angle, color, size=1.0):
    """Arrowhead with its tip at (x, y), pointing along angle (degrees)."""
    return (f'<path d="M0 0 L{-24 * size} {-17 * size} L{-24 * size} {17 * size} Z" '
            f'transform="translate({x} {y}) rotate({angle})" fill="{color}" '
            f'stroke="{color}" stroke-width="4" stroke-linejoin="round"/>')


def arrow(x1, y1, x2, y2, color=SALSA, width=9, dashed=False, both=False):
    ang = math.degrees(math.atan2(y2 - y1, x2 - x1))
    ux, uy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    sx, sy = (x1 + 18 * ux, y1 + 18 * uy) if both else (x1, y1)
    dash = f' stroke-dasharray="2 {width + 7}"' if dashed else ""
    s = (f'<path d="M{sx:.1f} {sy:.1f} L{x2 - 18 * ux:.1f} {y2 - 18 * uy:.1f}" '
         f'stroke="{color}" stroke-width="{width}" stroke-linecap="round"{dash}/>')
    s += head(x2, y2, ang, color)
    if both:
        s += head(x1, y1, ang + 180, color)
    return s


def heat(cx, y, n, label, bg, fg):
    w = n * 26 + 14 + len(label) * 11 + 28
    x = cx - w / 2
    s = (f'<rect x="{x}" y="{y}" width="{w}" height="38" rx="19" fill="{bg}" '
         f'stroke="{CHAR}" stroke-width="2.5"/>')
    for i in range(n):
        s += f'<g transform="translate({x + 14 + i * 26},{y + 7})">{PEPPER.format(f=fg)}</g>'
    return s + text(x + 14 + n * 26 + 8, y + 26, label, "fred", 18, fg, "start")


def chip(cx, cy, label, bg, border, size=15, font="fred"):
    w = len(label) * size * 0.56 + 28
    return (f'<rect x="{cx - w / 2:.1f}" y="{cy - size}" width="{w:.1f}" '
            f'height="{size * 2}" rx="{size}" fill="{bg}" stroke="{border}" '
            f'stroke-width="2.5"/>' + text(cx, cy + size * 0.36, label, font, size))


def frame(w, h, title, subtitle):
    return (f'<rect x="2" y="2" width="{w - 4}" height="{h - 4}" rx="30" '
            f'fill="{CREMA}" stroke="#E9D6B5" stroke-width="3"/>'
            + text(60, 78, title, "fred", 38, anchor="start")
            + text(60, 112, subtitle, "nun", 19, MUTED, "start"))


def place(art, cx, cy, s, ref):
    """Draw art (drawn around ref point) centered at (cx, cy), scaled by s."""
    return (f'<g transform="translate({cx} {cy}) scale({s}) '
            f'translate({-ref[0]} {-ref[1]})">{art}</g>')


# ---------------------------------------------------------------- pictures

ROBOT = f'''<g stroke="{CHAR}" stroke-width="3.5" stroke-linejoin="round">
<line x1="200" y1="200" x2="200" y2="184"/><circle cx="200" cy="180" r="7" fill="{SALSA}"/>
<rect x="156" y="200" width="88" height="58" rx="14" fill="{CHROME}"/>
<rect x="167" y="211" width="66" height="36" rx="9" fill="{CHAR}"/>
<rect x="138" y="262" width="124" height="64" rx="12" fill="{CHROME}"/>
<rect x="124" y="276" width="14" height="30" rx="6" fill="{CHROME}"/>
<rect x="262" y="276" width="14" height="30" rx="6" fill="{CHROME}"/>
<circle cx="162" cy="334" r="15" fill="{CHAR}"/><circle cx="238" cy="334" r="15" fill="{CHAR}"/>
<rect x="150" y="274" width="46" height="30" rx="6" fill="{CREMA}" stroke-width="2.5"/>
<rect x="204" y="274" width="46" height="30" rx="6" fill="{CREMA}" stroke-width="2.5"/>
</g>
<circle cx="186" cy="229" r="6" fill="{TACO}"/><circle cx="214" cy="229" r="6" fill="{TACO}"/>
<circle cx="162" cy="334" r="5" fill="{CHROME}"/><circle cx="238" cy="334" r="5" fill="{CHROME}"/>
''' + text(173, 294, "BLK", "fred", 13) + text(227, 294, "JAVA", "fred", 13)
ROBOT_REF = (200, 265)

LAPTOP = f'''<g stroke="{CHAR}" stroke-width="3.5" stroke-linejoin="round">
<rect x="505" y="192" width="190" height="124" rx="12" fill="{CHAR}"/>
<rect x="516" y="203" width="168" height="102" rx="5" fill="{CREMA}" stroke="none"/>
<path d="M482 318 L718 318 L732 338 Q734 344 726 344 L474 344 Q466 344 468 338 Z" fill="{CHROME}"/>
</g><rect x="578" y="324" width="44" height="8" rx="4" fill="#8C979F"/>
<g transform="translate(556,210) scale(0.44)">{LOGO}</g>'''
LAPTOP_REF = (600, 268)


def _commits(x0, y, n=4, gap=26, last=GUAC):
    s = f'<path d="M{x0} {y} H{x0 + gap * (n - 1)}" stroke="{CHAR}" stroke-width="3"/>'
    for i in range(n):
        c = last if i == n - 1 else "#fff"
        s += f'<circle cx="{x0 + i * gap}" cy="{y}" r="8" fill="{c}" stroke="{CHAR}" stroke-width="3"/>'
    return s


TEAM = (f'<path d="M942 302 a38 38 0 0 1 4 -76 a56 56 0 0 1 104 -8 a44 44 0 0 1 '
        f'12 84 Z" fill="{SKY}" stroke="{CHAR}" stroke-width="3.5" '
        f'stroke-linejoin="round"/>' + _commits(962, 262))
for _px, _col in [(960, TACO), (1000, SALSA), (1040, GUAC)]:
    TEAM += (f'<path d="M{_px - 21} 352 a21 21 0 0 1 42 0 Z" fill="{_col}" '
             f'stroke="{CHAR}" stroke-width="3" stroke-linejoin="round"/>'
             f'<circle cx="{_px}" cy="306" r="14" fill="{SKIN}" stroke="{CHAR}" stroke-width="3"/>')
TEAM_REF = (1004, 280)


def popup(note="Slowed arm", status=None, button="Back Up"):
    """The extension popup, drawn around (0, 0), about 180 x 150."""
    s = (f'<rect x="-90" y="-75" width="180" height="150" rx="14" fill="#fff" '
         f'stroke="{CHAR}" stroke-width="3.5"/>'
         f'<path d="M-90 -50 H90" stroke="{CHAR}" stroke-width="3"/>'
         f'<g transform="translate(-82 -71) scale(0.1)">{LOGO}</g>'
         + text(-56, -57, "Salsanator", "fred", 13, anchor="start")
         + f'<rect x="-76" y="-38" width="152" height="30" rx="7" fill="{CREMA}" '
           f'stroke="{MUTED}" stroke-width="2"/>'
         + text(-68, -18, note, "nun", 14, anchor="start"))
    if status:
        s += chip(0, 12, status, GREEN_BG, GUAC, 12)
    s += (f'<rect x="-60" y="34" width="120" height="30" rx="15" fill="{SALSA}" '
          f'stroke="{CHAR}" stroke-width="2.5"/>' + text(0, 55, button, "fred", 15, "#fff"))
    return s


def terminal():
    """The helper's terminal window, drawn around (0, 0), about 180 x 120."""
    return (f'<rect x="-90" y="-60" width="180" height="120" rx="12" fill="{CHAR}" '
            f'stroke="{CHAR}" stroke-width="3.5"/>'
            f'<circle cx="-72" cy="-44" r="5" fill="{SALSA}"/>'
            f'<circle cx="-56" cy="-44" r="5" fill="{TACO}"/>'
            f'<circle cx="-40" cy="-44" r="5" fill="{GUAC}"/>'
            + text(-74, -12, "> Target acquired:", "nun", 13, TACO, "start")
            + text(-74, 8, "  Control Hub.", "nun", 13, TACO, "start")
            + text(-74, 36, "> _", "nun", 13, "#fff", "start"))


def folder():
    """The robot code repo as a folder with commits, around (0, 0)."""
    return (f'<path d="M-80 -50 H-24 L-12 -36 H80 Q86 -36 86 -30 V52 Q86 58 80 58 '
            f'H-80 Q-86 58 -86 52 V-44 Q-86 -50 -80 -50 Z" fill="{TACO}" '
            f'stroke="{CHAR}" stroke-width="3.5" stroke-linejoin="round"/>'
            f'<path d="M-86 -22 H86" stroke="{CHAR}" stroke-width="3"/>'
            + _commits(-52, 18, 5, 26))


def commit_card():
    """One backup as a Git commit, around (0, 0)."""
    return (f'<rect x="-100" y="-62" width="200" height="124" rx="12" fill="#fff" '
            f'stroke="{CHAR}" stroke-width="3.5"/>'
            f'<rect x="-100" y="-62" width="200" height="34" rx="12" fill="{TACO}" '
            f'stroke="{CHAR}" stroke-width="3.5"/>'
            + text(0, -39, "1 commit", "fred", 16)
            + text(-86, -4, "MecanumTeleOp:", "fred", 15, anchor="start")
            + text(-86, 18, "Slowed arm", "nun", 15, anchor="start")
            + chip(-30, 42, "tested on bot", GREEN_BG, GUAC, 11, "nun")
            + text(86, 46, "7:43 PM", "nun", 12, MUTED, "end"))


def check(cx, cy, r=34):
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{GUAC}" stroke="{CHAR}" stroke-width="3.5"/>'
            f'<path d="M{cx - r * .45} {cy + r * .02} L{cx - r * .1} {cy + r * .36} '
            f'L{cx + r * .5} {cy - r * .34}" fill="none" stroke="#fff" '
            f'stroke-width="{r * .22}" stroke-linecap="round" stroke-linejoin="round"/>')


def stop(cx, cy, r=40):
    pts = " ".join(f"{cx + r * math.cos(math.radians(22.5 + 45 * i)):.1f},"
                   f"{cy + r * math.sin(math.radians(22.5 + 45 * i)):.1f}" for i in range(8))
    return (f'<polygon points="{pts}" fill="{SALSA}" stroke="{CHAR}" stroke-width="3.5" '
            f'stroke-linejoin="round"/>' + text(cx, cy + 7, "STOP", "fred", 19, "#fff"))


def wifi(cx, cy, color, s=1.0):
    arcs = "".join(
        f'<path d="M{cx - r * s:.1f} {cy - r * s * 0.2:.1f} A{r * s} {r * s} 0 0 1 '
        f'{cx + r * s:.1f} {cy - r * s * 0.2:.1f}" fill="none" stroke="{color}" '
        f'stroke-width="{8 * s}" stroke-linecap="round" transform="rotate(0)"/>'
        for r in (18, 34, 50))
    return arcs + f'<circle cx="{cx}" cy="{cy + 6 * s}" r="{7 * s}" fill="{color}"/>'


def backups_list():
    rows = [("Sat Dec 19, 10:34 AM", False), ("Wed Dec 16, 7:43 PM", True),
            ("Tue Dec 15, 4:02 PM", False)]
    s = (f'<rect x="-120" y="-66" width="240" height="132" rx="12" fill="#fff" '
         f'stroke="{CHAR}" stroke-width="3.5"/>')
    for i, (label, picked) in enumerate(rows):
        y = -50 + i * 40
        if picked:
            s += (f'<rect x="-108" y="{y}" width="216" height="32" rx="8" fill="{YELLOW_BG}" '
                  f'stroke="#D9921F" stroke-width="2.5"/>')
        s += text(-96, y + 22, label, "nun", 15, anchor="start")
    return s


def tick_list():
    s = (f'<rect x="-120" y="-66" width="240" height="132" rx="12" fill="#fff" '
         f'stroke="{CHAR}" stroke-width="3.5"/>')
    for i, (name, on) in enumerate([("AutoBlue", True), ("MecanumTeleOp", False),
                                    ("LogGamepad", False)]):
        y = -34 + i * 40
        fill = GUAC if on else "#fff"
        s += (f'<rect x="-100" y="{y - 13}" width="26" height="26" rx="6" fill="{fill}" '
              f'stroke="{CHAR}" stroke-width="3"/>')
        if on:
            s += (f'<path d="M-94 {y} L-89 {y + 6} L-80 {y - 6}" fill="none" stroke="#fff" '
                  f'stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')
        s += text(-62, y + 6, name, "nun", 16, anchor="start")
    return s


# ---------------------------------------------------------------- diagrams

def where_code_lives():
    w, h = 1200, 680
    o = [frame(w, h, "Where your robot code lives",
               "Every step copies your code to one more safe place. "
               "More peppers means safer.")]
    cards = [(65, "Control Hub", "Your Blocks and Java live\nhere, on the robot.",
              1, "Mild", TACO, CHAR, ROBOT, ROBOT_REF, 1.0),
             (465, "Your laptop", "Every backup is saved\nwith Git. No internet needed.",
              2, "Hot", SALSA, "#fff", LAPTOP, LAPTOP_REF, 1.0),
             (865, "Team GitHub", "The whole team has it,\neven if a laptop breaks.",
              3, "Ghost Pepper", CHAR, CREMA, TEAM, TEAM_REF, 1.0)]
    for x, name, desc, n, lab, bg, fg, art, ref, s in cards:
        cx = x + 135
        o.append(card(x, 160, 270, 330))
        o.append(place(art, cx, 265, s, ref))
        o.append(text(cx, 378, name, "fred", 26))
        o.append(text(cx, 406, desc, "nun", 16, MUTED, lh=1.32))
        o.append(heat(cx, 440, n, lab, bg, fg))
    for x1, x2, num, lab, sub in [(343, 457, "1", "Back Up", "robot Wi-Fi"),
                                  (743, 857, "2", "Push", "internet Wi-Fi")]:
        m = (x1 + x2) / 2
        o.append(arrow(x1, 262, x2, 262))
        o.append(badge(m, 218, num))
        o.append(text(m, 302, lab, "fred", 20) + text(m, 324, sub, "nun", 14, MUTED))
    o.append(f'<path d="M600 498 C600 580 200 580 200 522" fill="none" stroke="{GUAC}" '
             f'stroke-width="7" stroke-dasharray="2 14" stroke-linecap="round"/>'
             + head(200, 500, -90, GUAC))
    o.append(card(250, 590, 700, 66, GREEN_BG, GUAC, 18, False))
    o.append(text(600, 617, "Something broke? Get old code back", "fred", 20, GUAC))
    o.append(text(600, 642, "It goes back on the Hub as a copy with a new name, "
                  "so nothing is overwritten.", "nun", 16))
    return w, h, o, ("Where your robot code lives. Back Up copies your code from the "
                     "Control Hub to your laptop over the robot's Wi-Fi (heat level "
                     "Hot). Push copies it to your team's GitHub over internet Wi-Fi "
                     "(Ghost Pepper). Get old code back puts it on the Hub as a copy "
                     "with a new name.")


def parts():
    w, h = 1200, 700
    o = [frame(w, h, "The parts of Salsanator",
               "Two parts run on your laptop. The helper does all the copying "
               "and saving.")]
    # laptop zone
    o.append(f'<rect x="280" y="140" width="640" height="535" rx="26" fill="#FDEAC4" '
             f'stroke="{CHAR}" stroke-width="3" stroke-dasharray="12 10"/>')
    o.append(place(LAPTOP, 318, 166, 0.2, LAPTOP_REF))
    o.append(text(346, 174, "Your laptop", "fred", 20, anchor="start"))
    boxes = [(310, 190, 230, "Browser extension", "The popup you click.", popup(), 0.6),
             (310, 450, 230, "Helper", "A small program that waits\nin a terminal window.",
              terminal(), 0.72),
             (660, 450, 230, "Robot code repo", "Every backup is\none Git commit.",
              folder(), 0.72)]
    for x, y, bw, name, desc, art, s in boxes:
        cx = x + bw / 2
        o.append(card(x, y, bw, 200))
        o.append(f'<g transform="translate({cx} {y + 72}) scale({s})">{art}</g>')
        o.append(text(cx, y + 150, name, "fred", 21))
        o.append(text(cx, y + 173, desc, "nun", 14, MUTED, lh=1.25))
    # hub and GitHub outside
    o.append(card(20, 450, 200, 200))
    o.append(place(ROBOT, 120, 518, 0.55, ROBOT_REF))
    o.append(text(120, 600, "Control Hub", "fred", 21))
    o.append(text(120, 623, "On the robot", "nun", 14, MUTED))
    o.append(card(980, 450, 200, 200))
    o.append(place(TEAM, 1080, 522, 0.6, TEAM_REF))
    o.append(text(1080, 600, "Team GitHub", "fred", 21))
    o.append(text(1080, 623, "Online, for everyone", "nun", 14, MUTED))

    def label(cx, cy, s, size=16):
        wl = len(s) * size * 0.56 + 16
        return (f'<rect x="{cx - wl / 2:.1f}" y="{cy - size}" width="{wl:.1f}" '
                f'height="{size + 10}" rx="8" fill="{CREMA}"/>'
                + text(cx, cy, s, "fred", size))
    # arrows
    o.append(arrow(425, 396, 425, 444))
    o.append(text(446, 426, "Back Up or Restore", "fred", 17, anchor="start"))
    o.append(arrow(228, 550, 302, 550, both=True))
    o.append(label(265, 525, "adb") + label(265, 590, "robot Wi-Fi", 13))
    o.append(arrow(548, 550, 652, 550))
    o.append(text(600, 528, "save", "fred", 17))
    o.append(arrow(898, 550, 972, 550, dashed=True))
    o.append(label(935, 525, "push") + label(935, 590, "if ticked", 13))
    # safety note
    o.append(card(600, 190, 290, 200, GREEN_BG, GUAC, 20, False))
    o.append(f'<g transform="translate(636 232) scale(0.7)"><path d="M-16 -4 V-12 a16 16 0 0 1 32 0 V-4" '
             f'fill="none" stroke="{GUAC}" stroke-width="7"/><rect x="-22" y="-6" width="44" '
             f'height="34" rx="6" fill="{GUAC}"/></g>')
    o.append(text(662, 248, "Safe by design", "fred", 20, GUAC, "start"))
    o.append(text(622, 292, "The helper only listens to\nyour own laptop.\n"
                  "It never saves over a\nprogram on the Hub.", "nun", 16, anchor="start",
                  lh=1.35))
    return w, h, o, ("The parts of Salsanator. On your laptop, the browser extension "
                     "(the popup you click) asks the helper to back up or restore. "
                     "The helper copies files to and from the Control Hub with adb "
                     "over the robot's Wi-Fi, saves each backup as a Git commit in "
                     "the robot code repo, and pushes to team GitHub if that's ticked. "
                     "The helper only listens to your own laptop and never saves over "
                     "a program on the Hub.")


def _panels(o, steps, y, pw, ph, gap, x0, art_y):
    for i, (title, caption, art) in enumerate(steps):
        x = x0 + i * (pw + gap)
        cx = x + pw / 2
        o.append(card(x, y, pw, ph))
        o.append(badge(x + 34, y + 36, str(i + 1)))
        o.append(text(x + 62, y + 44, title, "fred", 21, anchor="start"))
        o.append(art(cx, y + art_y))
        o.append(text(cx, y + art_y + 112, caption, "nun", 15, MUTED, lh=1.32))
        if i < len(steps) - 1:
            o.append(arrow(x + pw + 6, y + art_y, x + pw + gap - 6, y + art_y, width=7))


def backup_steps():
    w, h = 1200, 560

    def p1(cx, cy):
        return f'<g transform="translate({cx} {cy})">{popup(status="Works on robot")}</g>'

    def p2(cx, cy):
        s = place(ROBOT, cx - 62, cy + 4, 0.42, ROBOT_REF)
        s += place(LAPTOP, cx + 62, cy + 8, 0.38, LAPTOP_REF)
        s += (f'<path d="M{cx - 32} {cy - 52} Q{cx} {cy - 86} {cx + 32} {cy - 52}" fill="none" '
              f'stroke="{SALSA}" stroke-width="5" stroke-linecap="round" stroke-dasharray="1 10"/>'
              + head(cx + 36, cy - 46, 50, SALSA, 0.6))
        s += chip(cx - 22, cy - 84, "BLK", CREMA, CHAR, 11)
        s += chip(cx + 26, cy - 92, "JAVA", CREMA, CHAR, 11)
        return s

    def p3(cx, cy):
        return f'<g transform="translate({cx} {cy})">{commit_card()}</g>'

    def p4(cx, cy):
        return (check(cx, cy - 22, 40)
                + f'<rect x="{cx - 100}" y="{cy + 30}" width="200" height="40" rx="10" '
                  f'fill="{GREEN_BG}" stroke="{GUAC}" stroke-width="2.5"/>'
                + text(cx, cy + 56, "Backed up at 7:43 PM", "fred", 15, GUAC))

    o = [frame(w, h, "What happens when you click Back Up",
               "It takes a few seconds. Here's what goes on.")]
    _panels(o, [
        ("You click", "Write what you changed,\npick how well it works,\nthen click Back Up.", p1),
        ("Copy", "The helper copies your open\nBlocks program and all Java\noff the Hub with adb.", p2),
        ("Save", "It updates your Blocks pages,\nthen Git saves one commit.\nNo half backups!", p3),
        ("Done!", "Push to GitHub ticked?\nThe helper gets teammates'\nchanges, then pushes.", p4),
    ], 150, 262, 370, 34, 30, 160)
    return w, h, o, ("What happens when you click Back Up, in 4 steps. 1: You write "
                     "what you changed, pick how well it works and click Back Up. "
                     "2: The helper copies your open Blocks program and all your Java "
                     "off the Hub with adb. 3: It updates the pages of your Blocks "
                     "programs, then Git saves it all as one commit with your note; if "
                     "any copy failed, nothing is saved. 4: A green box says "
                     "Backed up. If Push to GitHub is ticked, the helper gets "
                     "teammates' changes, then pushes.")


def restore_steps():
    w, h = 1200, 770

    def a1(cx, cy):
        return f'<g transform="translate({cx} {cy})">{backups_list()}</g>'

    def a2(cx, cy):
        return f'<g transform="translate({cx} {cy})">{tick_list()}</g>'

    def a3(cx, cy):
        return (f'<g transform="translate({cx} {cy})">'
                f'<rect x="-110" y="-30" width="220" height="56" rx="28" fill="{SALSA}" '
                f'stroke="{CHAR}" stroke-width="3"/>' + text(0, 6, "Restore as a copy", "fred", 20, "#fff")
                + '</g>')

    o = [frame(w, h, "Getting old code back",
               "Your current program is never touched. The old one comes back "
               "as a copy next to it.")]
    _panels(o, [
        ("Pick a backup", "Pick by date, who made it\nand its note. The last\n15 are listed.", a1),
        ("Tick programs", "Tick what you want back.\nThe open program is\nalready ticked.", a2),
        ("Restore", "Click it, then confirm.\nThe copy's name starts\nwith the backup's date.", a3),
    ], 150, 346, 310, 46, 40, 150)
    # question
    o.append(f'<path d="M1003 466 V502 Q1003 518 987 518 H824" fill="none" stroke="{SALSA}" '
             f'stroke-width="7" stroke-linecap="round"/>' + head(806, 518, 180, SALSA))
    o.append(card(400, 491, 400, 54, YELLOW_BG, "#D9921F", 27, False))
    o.append(text(600, 525, "Is that name already on the Hub?", "fred", 19))
    o.append(arrow(500, 552, 380, 592, GUAC, 7))
    o.append(arrow(700, 552, 820, 592, SALSA, 7))
    o.append(text(420, 562, "No", "fred", 19, GUAC, "end"))
    o.append(text(780, 562, "Yes", "fred", 19, SALSA, "start"))
    # outcomes
    o.append(card(40, 600, 540, 140, GREEN_BG, GUAC, 20, False))
    o.append(check(98, 650, 30))
    o.append(text(146, 640, "Your copy lands on the Hub", "fred", 20, GUAC, "start"))
    o.append(chip(233, 670, "Dec16_743pm_AutoBlue", "#fff", GUAC, 13, "nun"))
    o.append(text(146, 708, "Java class and OpMode names get the date\ntoo, "
                  "so it still builds.", "nun", 15, MUTED, "start"))
    o.append(card(620, 600, 540, 140, RED_BG, SALSA, 20, False))
    o.append(stop(680, 652, 32))
    o.append(text(732, 640, "Stop. Nothing is copied.", "fred", 20, SALSA, "start"))
    o.append(text(732, 670, "Nothing on the Hub gets replaced.\nChange the name's "
                  "start under Advanced\nand try again.", "nun", 15, MUTED, "start", 1.3))
    return w, h, o, ("Getting old code back in 3 steps. 1: Pick a backup by date, who "
                     "made it and its note (the last 15 are listed). 2: Tick the "
                     "programs you want; the open one is already ticked. 3: Click "
                     "Restore as a copy and confirm. If a program with the new name is "
                     "already on the Hub, it stops and nothing is copied. Otherwise "
                     "the copy lands on the Hub with the backup's date in front, like "
                     "Dec16_743pm_AutoBlue, and Java class and OpMode names get the "
                     "date too so it still builds.")


def blocks_pages():
    w, h = 1200, 600

    def files(cx, cy):
        s = ""
        for i, (name, bg) in enumerate([("AutoRed.blk", YELLOW_BG), ("RobotParts.java", SKY),
                                        ("robot configuration", GREEN_BG)]):
            y = cy - 66 + i * 46
            s += (f'<rect x="{cx - 110}" y="{y}" width="220" height="36" rx="8" fill="{bg}" '
                  f'stroke="{CHAR}" stroke-width="2.5"/>'
                  f'<path d="M{cx - 96} {y + 9} h14 l6 6 v13 h-20 Z" fill="#fff" stroke="{CHAR}" '
                  f'stroke-width="2" stroke-linejoin="round"/>'
                  + text(cx - 66, y + 24, name, "nun", 15, anchor="start"))
        return s

    def makers(cx, cy):
        s = ""
        for i, (label, sub, bg, border) in enumerate([
                ("Fixed rules", "write the words", GREEN_BG, GUAC),
                ("Hub's Blocks editor", "draws the picture, hidden", SKY, "#5B8DB8")]):
            y = cy - 64 + i * 70
            s += (f'<rect x="{cx - 120}" y="{y}" width="240" height="58" rx="12" fill="{bg}" '
                  f'stroke="{border}" stroke-width="2.5"/>'
                  + text(cx, y + 25, label, "fred", 17) + text(cx, y + 46, sub, "nun", 14, MUTED))
        return s

    def page(cx, cy):
        x, y = cx - 100, cy - 78
        s = (f'<rect x="{x}" y="{y}" width="200" height="156" rx="10" fill="#fff" '
             f'stroke="{CHAR}" stroke-width="3"/>' + text(x + 14, y + 26, "AutoRed", "fred", 17, anchor="start"))
        for i, wd in enumerate((150, 120, 140)):
            s += f'<rect x="{x + 14}" y="{y + 40 + i * 14}" width="{wd}" height="7" rx="3.5" fill="{CHROME}"/>'
        s += f'<rect x="{x + 52}" y="{y + 54}" width="70" height="7" rx="3.5" fill="#0969da"/>'
        purple = "#9A5BA6"
        s += (f'<rect x="{x + 14}" y="{y + 90}" width="16" height="56" rx="3" fill="{purple}"/>'
              f'<rect x="{x + 14}" y="{y + 90}" width="96" height="14" rx="3" fill="{purple}"/>'
              f'<rect x="{x + 30}" y="{y + 108}" width="120" height="14" rx="3" fill="#5B80A5"/>'
              f'<rect x="{x + 30}" y="{y + 126}" width="80" height="14" rx="3" fill="{purple}"/>')
        return s

    o = [frame(w, h, "How the Blocks pages are made",
               "Every backup, on your laptop. Your page is only as good as your notes.")]
    _panels(o, [
        ("Your files", "Your Blocks programs, Java\nand robot configuration,\nfresh from this backup.", files),
        ("Made on your laptop", "Only programs that changed\nare drawn again. The page\nlinks the Java each one calls.", makers),
        ("On GitHub", "One page per program in\nblocks-docs, pushed with\nyour code. No robot needed.", page),
    ], 150, 346, 318, 41, 40, 150)
    o.append(card(40, 500, 1120, 64, GREEN_BG, GUAC, 32, False))
    o.append(text(600, 541, "No AI: the notes on the page are exactly what you typed in your blocks.",
                  "fred", 20, GUAC))
    return w, h, o, ("How the Blocks pages are made, in 3 steps. 1: Your files: your Blocks "
                     "programs, Java and robot configuration, fresh from this backup. 2: Made on "
                     "your laptop: fixed rules write the words, and the Hub's own Blocks editor "
                     "draws the picture in a hidden browser. Only programs that changed are drawn "
                     "again, and the page links the Java each one calls. 3: On GitHub: one page per "
                     "program in blocks-docs, pushed with your code, so no robot is needed to "
                     "read it. No AI: the notes on the page are exactly what you typed in your blocks.")


def wifi_switch():
    w, h = 1200, 440

    def save_icon(cx, cy):
        return f'<g transform="translate({cx} {cy}) scale(0.6)">{folder()}</g>'

    steps = [("Robot Wi-Fi", "Copy code off the Hub", lambda cx, cy: wifi(cx, cy + 10, TACO)),
             ("Save", "No network needed", save_icon),
             ("Internet Wi-Fi", "Push to GitHub", lambda cx, cy: wifi(cx, cy + 10, "#3B7DBF")),
             ("Back to robot Wi-Fi", "Ready for the next one", lambda cx, cy: wifi(cx, cy + 10, TACO))]
    o = [frame(w, h, "Switch Wi-Fi automatically",
               "Optional. The helper hops to internet Wi-Fi to push, then comes back.")]
    pw, gap, x0, y = 245, 50, 40, 150
    for i, (title, sub, art) in enumerate(steps):
        x = x0 + i * (pw + gap)
        cx = x + pw / 2
        o.append(card(x, y, pw, 190))
        o.append(badge(x + 32, y + 32, str(i + 1)))
        o.append(art(cx, y + 74))
        o.append(text(cx, y + 142, title, "fred", 20))
        o.append(text(cx, y + 166, sub, "nun", 15, MUTED))
        if i < 3:
            o.append(arrow(x + pw + 6, y + 95, x + pw + gap - 6, y + 95, width=7))
    o.append(f'<path d="M1052 348 C1052 410 162 410 162 362" fill="none" stroke="{MUTED}" '
             f'stroke-width="5" stroke-dasharray="2 12" stroke-linecap="round"/>'
             + head(162, 348, -90, MUTED, 0.7))
    o.append(text(607, 416, "every backup", "nun", 15, MUTED))
    return w, h, o, ("Switch Wi-Fi automatically, in 4 steps: 1 on robot Wi-Fi, copy "
                     "code off the Hub. 2 Save the backup, no network needed. 3 On "
                     "internet Wi-Fi, push to GitHub. 4 Back to robot Wi-Fi, ready for "
                     "the next backup.")


def banner():
    """The README's title: the logo, the name and the tagline."""
    w, h = 900, 260
    o = [
         f'<rect x="0" y="0" width="{w}" height="{h}" rx="36" fill="{CHAR}"/>',
         f'<g transform="translate(40 30)">{LOGO}</g>',
         f'<text x="262" y="140" class="fred" font-size="104"><tspan fill="{CREMA}">Salsa'
         f'</tspan><tspan fill="{TACO}">nator</tspan></text>',
         f'<text x="520" y="198" class="nun" font-size="34" style="font-weight:800" fill="{CREMA}" text-anchor="middle">I\'ll be back'
         f'<tspan fill="#E2432F">(ed up)</tspan></text>']
    return w, h, o, ("Salsanator: I'll be back(ed up) The logo is a taco, half tortilla "
                     "and half chrome robot, wearing dark sunglasses with its red eye "
                     "glowing through.")


DIAGRAMS = {
    "banner": banner,
    "where-code-lives": where_code_lives,
    "parts": parts,
    "backup-steps": backup_steps,
    "restore-steps": restore_steps,
    "blocks-pages": blocks_pages,
    "wifi-switch": wifi_switch,
}


# ---------------------------------------------------------------- output

def _font_face(family, filename, chars):
    font = TTFont(FONTS / filename)
    opts = subset.Options()
    opts.flavor = "woff2"
    opts.layout_features = ["*"]
    sub = subset.Subsetter(opts)
    sub.populate(text=chars)
    sub.subset(font)
    buf = io.BytesIO()
    font.flavor = "woff2"
    font.save(buf)
    data = base64.b64encode(buf.getvalue()).decode()
    return f"@font-face{{font-family:{family};src:url(data:font/woff2;base64,{data}) format('woff2')}}"


def render(name, build):
    w, h, parts_, alt = build()
    body = "\n".join(parts_)
    used = {"fred": "", "nun": ""}
    for cls, s in re.findall(r'class="(\w+)"[^>]*>(.*?)</text>', body):
        used[cls] += re.sub(r"<[^>]+>", "", s)
    css = (_font_face("SalsaFredoka", "Fredoka-SemiBold.woff2", used["fred"] or "a")
           + _font_face("SalsaNunito", "Nunito.woff2", used["nun"] or "a")
           + ".fred{font-family:SalsaFredoka,Fredoka,sans-serif;font-weight:600}"
           ".nun{font-family:SalsaNunito,Nunito,sans-serif;font-weight:600}")
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" '
           f'height="{h}" role="img" aria-label="{escape(alt)}">\n'
           f'<!-- Made by scripts/make_diagrams.py. Edit that, not this file. -->\n'
           f'<style>{css}</style>\n{body}\n</svg>\n')
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.svg").write_text(svg)
    return OUT / f"{name}.svg"


if __name__ == "__main__":
    for name, build in DIAGRAMS.items():
        path = render(name, build)
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size // 1024} KB")
