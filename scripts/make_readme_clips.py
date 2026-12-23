#!/usr/bin/env python3
"""Cuts the README's animated clips (docs/videos/preview-*.gif) from the raw recordings.

    python3 scripts/make_readme_clips.py hub-backups/tutorial-<time> hub-backups/setup-<time>

The finished videos are scaled down from a 2880x1800 screen, which makes the popup's text
too small in a GIF. This reads the raw, full-resolution screen.mp4 of each recording
instead, crops each part of a clip to the popup with the page beside it (or to the
Blocks editor), and puts a short step caption in a band on top.

The times below are in seconds of the recordings made on 2026-12-23; after re-recording,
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
                       [(24.8, 85.3, "popup")],
                       [(24.8, 34.2, "Open the popup: it knows which program is open"),
                        (34.2, 39.0, "It says which robot you're on"),
                        (39.0, 42.9, "1. Type what you changed"),
                        (42.9, 45.3, "2. Pick how well it works"),
                        (45.3, 47.6, "3. Click Back Up"),
                        (47.6, 59.6, "It hops to the internet Wi-Fi for GitHub, step by step"),
                        (59.6, 71.5, "The first time, it says why"),
                        (71.5, 78.6, "✓ Backed up, and back on the robot's Wi-Fi"),
                        (78.6, 85.3, "Ghost Pepper: on this laptop and GitHub")]),
    "preview-unsaved": ("tutorial", 2.0,
                        [(85.3, 98.65, "left"), (98.65, 107.35, "popup"), (107.35, 113.2, "left")],
                        [(85.3, 90.4, "Change something: speed 0.8 → 0.5"),
                         (90.4, 98.65, "Forgot to save? It says Not saved"),
                         (98.65, 107.35, "The popup warns you before a backup"),
                         (107.35, 113.2, "Click Save OpMode: all good")]),
    "preview-restore": ("tutorial", 2.0,
                        [(150.8, 179.1, "popup"), (179.1, 194.7, "left")],
                        [(150.8, 154.9, "Open the Get old code back tab"),
                         (154.9, 161.6, "Pick a backup: when, who, and the note"),
                         (161.6, 164.4, "Your open program is already ticked"),
                         (164.4, 173.7, "Restore as a copy, then confirm"),
                         (173.7, 179.1, "It's on the Hub under a dated name"),
                         (179.1, 185.4, "Open the copy from the Blocks page"),
                         (185.4, 194.7, "The old version: speed is back to 0.8")]),
    "preview-setup": ("setup", 2.0,
                      [(92.1, 114.6, "popup"), (114.6, 161.7, "lower"), (161.7, 174.9, "popup")],
                      [(92.1, 103.15, "Click Salsanator: its setup page opens"),
                       (103.15, 114.6, "1. Your team's robot code: already picked"),
                       (114.6, 127.0, "2. Robot Wi-Fi filled in; type the internet one"),
                       (127.0, 134.9, "On a Mac, add both Wi-Fi passwords"),
                       (134.9, 144.1, "Switch Wi-Fi stays on"),
                       (144.1, 151.1, "3. Send backups to GitHub? Yes"),
                       (151.1, 161.7, "Finish setup: no token to copy"),
                       (161.7, 174.9, "Connected, and it names your robot")]),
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
