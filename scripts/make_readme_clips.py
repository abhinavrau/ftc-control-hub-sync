#!/usr/bin/env python3
"""Cuts the README's animated clips (docs/videos/preview-*.gif) from the raw recordings.

    python3 scripts/make_readme_clips.py hub-backups/tutorial-<time> hub-backups/setup-<time>

The finished videos are scaled down from a 2880x1800 screen, which makes the popup's text
too small in a GIF. This reads the raw, full-resolution screen.mp4 of each recording
instead, crops each part of a clip to what matters (the popup, or the Blocks editor),
and puts a short step caption in a band on top.

The times below are in seconds of the recordings made on 2026-12-19; after re-recording,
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
CROPS = {
    "popup": (1300, 160, 1340, 1116),  # the toolbar popup, with a little of the page beside it
    "left": (0, 160, 1340, 1116),      # the Blocks editor: Save OpMode and the speed block
}
W, H, BAND = 960, 800, 64
FPS = 10

# name: (recording, speed-up, [(from, to, crop)], [(from, to, caption)])
CLIPS = {
    "preview-backup": ("tutorial", 1.5,
                       [(30.0, 58.5, "popup")],
                       [(30.0, 40.4, "Open the popup: it knows which program is open"),
                        (40.4, 44.3, "1. Type what you changed"),
                        (44.3, 47.7, "2. Pick how well it works"),
                        (47.7, 51.0, "3. Click Back Up"),
                        (51.0, 58.5, "✓ Backed up, with your note")]),
    "preview-unsaved": ("tutorial", 2.0,
                        [(60.0, 75.0, "left"), (75.0, 89.0, "popup"), (89.0, 93.0, "left")],
                        [(60.0, 65.2, "Change something: speed 0.8 → 0.5"),
                         (65.2, 75.0, "Forgot to save? It says Not saved"),
                         (75.0, 89.0, "The popup warns you before a backup"),
                         (89.0, 93.0, "Click Save OpMode: all good")]),
    "preview-restore": ("tutorial", 2.0,
                        [(116.0, 146.0, "popup"), (146.0, 163.0, "left")],
                        [(116.0, 125.4, "Pick a backup: when, who, and the note"),
                         (125.4, 129.1, "Your open program is already ticked"),
                         (129.1, 141.0, "Restore as a copy, then confirm"),
                         (141.0, 146.0, "It's on the Hub under a dated name"),
                         (146.0, 152.4, "Open the copy from the Blocks page"),
                         (152.4, 163.0, "The old version: speed is back to 0.8")]),
    "preview-setup": ("setup", 1.5,
                      [(193.0, 232.0, "popup")],
                      [(193.0, 202.0, "Click the extension's icon"),
                       (202.0, 205.8, "Paste the token from config.local.json"),
                       (205.8, 216.3, "Connected to robot: you're set up"),
                       (216.3, 232.0, "Using GitHub? Tick Push to GitHub")]),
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
