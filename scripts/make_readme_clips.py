#!/usr/bin/env python3
"""Cuts the README's animated clips (docs/videos/preview-*.gif) from the raw recordings.

    python3 scripts/make_readme_clips.py hub-backups/tutorial-<time> hub-backups/setup-<time>

The finished videos are scaled down from a 2880x1800 screen, which makes the popup's text
too small in a GIF. This reads the raw, full-resolution screen.mp4 of each recording
instead, crops each part of a clip to the popup with the page beside it (or to the
Blocks editor), and puts a short step caption in a band on top.

The times below are in seconds of the recordings made on 2026-12-20 (evening); after re-recording,
read the new times from the subtitles in captions.ass and update CLIPS.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "videos"

# Crops of the raw 2880x1800 screen: x, y, width, height (same size, so they cut cleanly).
# Wide enough to show the page around the popup, and below the menu bar.
CROPS = {
    "popup": (640, 70, 2240, 1400),  # the toolbar popup, with the page beside it
    "left": (0, 70, 2240, 1400),     # the Blocks editor: Save OpMode and the speed block
    "lower": (640, 400, 2240, 1730),  # the setup page's lower half: Wi-Fi passwords, Finish setup
}
W, H, BAND = 1200, 750, 64
FPS = 10

# name: (recording, speed-up, [(from, to, crop)], [(from, to, caption)])
CLIPS = {
    "preview-backup": ("tutorial", 2.0,
                       [(25.1, 73.5, "popup")],
                       [(25.1, 34.5, "Open the popup: it knows which program is open"),
                        (34.5, 38.2, "1. Type what you changed"),
                        (38.2, 40.6, "2. Pick how well it works"),
                        (40.6, 42.9, "3. Click Back Up"),
                        (42.9, 54.8, "It hops to the internet Wi-Fi for GitHub, step by step"),
                        (54.8, 59.7, "The first time, it says why"),
                        (59.7, 66.8, "✓ Backed up, and back on the robot's Wi-Fi"),
                        (66.8, 73.5, "Ghost Pepper: on this laptop and GitHub")]),
    "preview-unsaved": ("tutorial", 2.0,
                        [(73.5, 86.8, "left"), (86.8, 95.5, "popup"), (95.5, 101.2, "left")],
                        [(73.5, 78.5, "Change something: speed 0.8 → 0.5"),
                         (78.5, 86.8, "Forgot to save? It says Not saved"),
                         (86.8, 95.5, "The popup warns you before a backup"),
                         (95.5, 101.2, "Click Save OpMode: all good")]),
    "preview-restore": ("tutorial", 2.0,
                        [(138.4, 166.3, "popup"), (166.3, 182.6, "left")],
                        [(138.4, 142.5, "Open the Get old code back tab"),
                         (142.5, 149.1, "Pick a backup: when, who, and the note"),
                         (149.1, 152.0, "Your open program is already ticked"),
                         (152.0, 160.9, "Restore as a copy, then confirm"),
                         (160.9, 166.3, "It's on the Hub under a dated name"),
                         (166.3, 173.3, "Open the copy from the Blocks page"),
                         (173.3, 182.6, "The old version: speed is back to 0.8")]),
    "preview-setup": ("setup", 2.0,
                      [(91.3, 113.9, "popup"), (113.9, 161.0, "lower"), (161.0, 171.9, "popup")],
                      [(91.3, 102.5, "Click Salsanator: its setup page opens"),
                       (102.5, 113.9, "1. Your team's robot code: already picked"),
                       (113.9, 126.3, "2. Robot Wi-Fi filled in; type the internet one"),
                       (126.3, 134.2, "On a Mac, add both Wi-Fi passwords"),
                       (134.2, 143.3, "Switch Wi-Fi stays on"),
                       (143.3, 150.4, "3. Send backups to GitHub? Yes"),
                       (150.4, 161.0, "Finish setup: no token to copy"),
                       (161.0, 171.9, "Connected to robot: you're set up")]),
}


def ass_time(t: float) -> str:
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def make(name: str, raw: Path, ffmpeg: str) -> Path:
    _, speed, parts, captions = CLIPS[name]
    start, end = parts[0][0], parts[-1][1]

    def out_t(t: float) -> float:
        return (t - start) / speed

    events = "\n".join(f"Dialogue: 0,{ass_time(out_t(a))},{ass_time(out_t(b))},Cap,,0,0,0,,{text}"
                       for a, b, text in captions)
    ass = Path(tempfile.mkdtemp(prefix="clip-")) / f"{name}.ass"
    ass.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H + BAND}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Helvetica Neue,32,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,0,0,8,20,20,13,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
{events}
""", encoding="utf-8")

    chains, labels = [], []
    for i, (a, b, crop) in enumerate(parts):
        x, y, w, h = CROPS[crop]
        chains.append(f"[0:v]trim=start={a - start}:end={b - start},setpts=(PTS-STARTPTS)/{speed},"
                      f"crop={w}:{h}:{x}:{y},scale={W}:{H}:flags=lanczos,fps={FPS}[v{i}]")
        labels.append(f"[v{i}]")
    graph = ";".join(chains) + (
        f";{''.join(labels)}concat=n={len(parts)}:v=1:a=0,"
        f"pad={W}:{H + BAND}:0:{BAND}:color=0x1f2937,"
        f"ass={ass}:fontsdir=/System/Library/Fonts,split[a][b];"
        "[a]palettegen=max_colors=128:stats_mode=diff[p];"
        "[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle")
    gif = OUT / f"{name}.gif"
    subprocess.run([ffmpeg, "-v", "error", "-y", "-ss", str(start), "-t", str(end - start),
                    "-i", str(raw), "-filter_complex", graph, str(gif)], check=True)
    return gif


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    raws = {"tutorial": Path(sys.argv[1]) / "screen.mp4", "setup": Path(sys.argv[2]) / "screen.mp4"}
    for name, (rec, *_rest) in CLIPS.items():
        gif = make(name, raws[rec], ffmpeg)
        print(f"{gif.relative_to(ROOT)}: {gif.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
