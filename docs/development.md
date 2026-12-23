# Development and testing

For anyone changing this tool. Students using it only need the
[README](../README.md).

## Run the tests

```
python3 -m pip install pytest
python3 -m pytest
```

No Control Hub is needed. The tests fake the Hub at the three places the
helper touches it: a fake `adb` backed by a temp folder playing `/sdcard`, a
local TCP listener playing the Hub's port 8080, and fake `netsh`,
`networksetup` and `nmcli` that log their arguments and turn the fake Hub on
or off. The fake adb answers `getprop ro.serialno` and the listener serves
`js/rcInfo.json` (name, serial number and a made-up Wi-Fi password), so a test
can swap in another Hub with `hub.set(serial=..., device_name=...)`. Backups
land in `robots/FTC-TEST-RC/` (`ROBOT` in `tests/conftest.py`). Git is real,
with a local bare repo as `origin`.

```mermaid
flowchart LR
    T["pytest"] --> H["local_helper.py<br/>(real code)"]
    H --> A["fake adb<br/>temp folder = /sdcard"]
    H --> P["fake port 8080<br/>listener"]
    H --> W["fake netsh / networksetup / nmcli"]
    H --> G["real git<br/>+ local bare origin"]
    E["Playwright Chromium<br/>+ extension"] --> H
```

* `tests/test_unit.py`: validation, timestamps, backup pruning, the Java
  renamer (golden files in `tests/golden/rename/`).
* `tests/test_integration.py`: the helper over real HTTP against the fake Hub,
  one test or more per acceptance-checklist item.
* `tests/test_hub_smoke.py`: runs the real-Hub script against the fake Hub.
* `tests/test_extension.py`: loads the extension in Chromium with Playwright
  and drives the popup against the helper and fake Hub (badges, token field,
  sync, restore picker and confirm, 401 and 409 messages, popup closed
  mid-sync). It also fails on any Chrome manifest warning. Skipped unless
  Playwright is installed; needs port 47821 free:

  ```
  python3 -m pip install playwright
  python3 -m playwright install chromium
  python3 -m pytest tests/test_extension.py
  ```
* `tests/test_robots.py`: more than one robot: `robots.json` rules, a second
  Hub (new robot or replacement Hub), renaming, and restores that refuse
  another robot's backup.
* `tests/test_setup.py`: the one-command setup (`scripts/setup.py`) with real
  Git and fake `gh`, `systemctl` and `launchctl`, including the Windows startup
  file and the macOS LaunchAgent. The starters themselves are checked with
  `shellcheck setup.sh` and by parsing `scripts/setup_windows.ps1` in `pwsh`;
  they were run against fake `winget` and `dnf`, but not yet on a real Windows,
  Mac or Fedora laptop.
* `tests/test_pictures.py`: pages and pictures of Blocks code (`blocks-docs/`). It draws
  with a small fake Blockly (`tests/fake_editor/`) that FakeHub serves on its
  port 8080, in a real headless Chrome or Chromium (`FTC_CHROMIUM_PATH`, or one
  on the `PATH`); those tests skip without one. To draw the SDK's own samples
  with the real Blocks editor files, download `Blocks-<version>.aar` from Maven
  Central (`org/firstinspires/ftc/Blocks`) and run:

  ```
  FTC_BLOCKS_AAR=path/to/Blocks-12.0.0.aar FTC_PICTURES_OUT=/tmp/pictures \
    python3 -m pytest tests/test_pictures.py
  ```
* `tests/test_recordings.py`: checks the fake adb against output recorded from
  a real Hub (skips until the first real-Hub session).

CI does not run on its own, so it never uses billed GitHub Actions minutes.
Run the tests locally before you push. To run CI anyway, open the repo's
**Actions** tab, pick **tests**, and click **Run workflow**: it runs the suite
on Windows, macOS and Ubuntu, plus Fedora in a container, and a separate
Ubuntu job runs the extension tests and `web-ext lint` (Firefox's manifest
checker). macOS minutes cost the most. To lint the extension locally:
`npx --yes web-ext@10 lint --source-dir extension --self-hosted --warnings-as-errors`. The Firefox popup itself is checked by hand; see
[`extension/FIREFOX_CHECKLIST.md`](../extension/FIREFOX_CHECKLIST.md).

A Claude code review is also manual: **Actions** → **Claude Code Review** →
**Run workflow**, with the pull request's number
(`.github/workflows/claude-code-review.yml`).

## Real-Hub session

With the laptop on the Hub's Wi-Fi and a throwaway robot repo (never the
team's real one):

```
python3 scripts/hub_smoke.py --robot-repo ~/zz-throwaway-robot
```

It backs up the Hub's `/sdcard/FIRST` to `hub-backups/` first, records adb
output into `tests/recordings/` (commit those), checks the folder layout, runs
a sync and restore round trip with `ZZTest_` files, and deletes them at the
end. Add `--wifi --hub-ssid ... --internet-ssid ...` to test Wi-Fi switching,
or `--keep-restored` to leave the restored OpMode for the OnBot Java Build and
Driver Station checks (then `--cleanup-only`). It prints the manual checks at
the end.

## README screenshots

The popup pictures in `docs/images/` are taken in headless Chromium with
Playwright, using the same fake Hub and helper fixtures as
`tests/test_extension.py`, at 2x scale. Retake them if the popup's look changes:

```bash
FTC_SCREENSHOTS=1 python3 -m pytest tests/test_screenshots.py
```

## README diagrams

The drawings in `docs/diagrams/` are SVGs built by
`scripts/make_diagrams.py`, in the brand colors and fonts from
[brand.md](brand.md). Change the wording or layout in the script, never in
the SVGs, then rebuild:

```bash
python3 -m pip install fonttools brotli
python3 scripts/make_diagrams.py
```

Each SVG carries only the letters it uses from Fredoka and Nunito, embedded
as base64, because GitHub shows README SVGs as images, which can't load
outside fonts. Open the SVGs in a browser to check them before committing.
If you change a diagram's wording, update its `alt` text in the README too
(the script's alt text for each one is a good start). Rebuilding with a newer
`fonttools` can rewrite the embedded fonts of diagrams you didn't change; keep
only the ones you meant to change (`git checkout -- docs/diagrams/<name>.svg`).

## The Blocks page screenshot

`docs/images/blocks-docs-page.png` (in the README) is a program's page in
`blocks-docs/`, made the way a backup makes it, from a made-up team's robot repo:
some of the FTC SDK's sample programs, an "Arm Auto" program that calls the
team's `@ExportToBlocks` Java, and a robot configuration. No Hub is needed, and
nothing comes from a real team. The pictures are drawn with the SDK's real
Blocks editor from the Blocks `.aar` on Maven Central, and GitHub's Markdown API
turns the page into HTML:

```bash
python3 scripts/blocks_docs_screenshot.py   # --aar Blocks-12.0.0.aar to skip the download
```

It needs Chrome (or Edge, Chromium, Brave), Playwright, `gh` and the internet.

## Videos

The videos in `docs/videos/` are recorded on a real Control Hub, on a Mac, by
scripts that drive a visible Chromium window, the extension's real toolbar
popup and the Hub's real web pages, then add a title band on top and
subtitles under the title, above the picture, where a player's controls can't cover them (`scripts/video_kit.py`). Each needs Playwright,
`imageio-ffmpeg`, Screen Recording permission for the terminal app, the
laptop on the Hub's Wi-Fi, and nobody touching the Mac while it records:

| Script | Makes | Notes |
| --- | --- | --- |
| `python3 scripts/tutorial_video.py` | `tutorial.mp4` | Puts `MecanumTeleOp` (and the restored copy) on the Hub and deletes both at the end. The active robot configuration needs motors `frontLeft`, `frontRight`, `backLeft`, `backRight`. Backups go to a new temporary repo that pushes to a throwaway GitHub repo (`GITHUB_REPO`, force-pushed back to a fresh start each run), with Wi-Fi switching on between the Hub's Wi-Fi and the internet Wi-Fi, so each backup shows the live Wi-Fi steps. On a Mac, put both Wi-Fi passwords in `demo-wifi.local.json` (ignored by Git) first. |
| `python3 scripts/setup_video.py --robot-repo <throwaway clone>` | `setup.mp4` | A real zsh in a stand-in home folder, drawn in the browser, running `bash setup.sh`. Stand-ins for `gh` and `launchctl` keep this Mac's account out of it: GitHub shows a made-up student (Maya Lee) and team (`YOUR-TEAM`), `gh auth login` is real only up to the one-time code, and the helper starts as a background process, not a login item. Clones this checkout's committed files as the tool and the `--robot-repo` clone as `YOUR-TEAM/team-12345-robot-code`; add `--code-from .` to record uncommitted changes. The setup page fills in the robot Wi-Fi it sees, the internet Wi-Fi name is typed, made-up passwords are typed into the Mac password boxes (they show as dots), and Switch Wi-Fi stays on; nothing switches in this video. No helper of your own may be running. |
| `python3 scripts/hub_e2e_video.py --robot-repo <throwaway clone>` | `e2e.mp4` + `report.md` | Not a tutorial: checks 13 steps on the real Hub and records them as proof. |

Output goes to `hub-backups/` (ignored by Git); copy the final videos into
`docs/videos/`. The Hub's home page shows its Wi-Fi password, so the tutorial
and setup scripts never open it.

The README's animated clips (`docs/videos/preview-*.gif`) are cut from the raw,
full-resolution `screen.mp4` of a recording, cropped to the popup with the page
beside it (or the Blocks editor), with a step caption on top. Rebuild them after re-recording
(update the times in `CLIPS` from the new `captions.ass` first):

```bash
python3 scripts/make_readme_clips.py hub-backups/tutorial-<time> hub-backups/setup-<time>
```

GitHub only plays a video in the README when it was uploaded through the
README editor on github.com. Drag the new `tutorial.mp4` and `setup.mp4` into
it, and replace the `user-attachments` links in the README (the two players,
and the setup video link in One-time setup).
