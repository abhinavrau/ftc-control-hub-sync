# Reference: config, API and guarantees

The details behind the [README](../README.md). Students don't need this page to
use the tool; it's for mentors, curious students and anyone changing the code.

## Config keys (`config.local.json`)

| Key | Default | Meaning |
| --- | --- | --- |
| `helper_token` | required | At least 24 characters. Setup makes one and hands it to the extension. |
| `code_repo_path` | required | The robot code repo. |
| `auto_wifi` | `false` | Default for the extension's auto-switch toggle. |
| `hub_ssid`, `internet_ssid` | `""` | Default Wi-Fi names. |
| `macos_wifi_device` | `en0` | Wi-Fi interface for `networksetup`. |
| `wifi_passwords` | `{}` | Mac only: Wi-Fi name to password, set from the setup page. macOS 15 joins a saved network from `networksetup` only with its password (otherwise it prints `Failed to join network … -3900` and exits 0). Never returned by `GET /setup`. |
| `auto_push` | `false` | Default for "Push to GitHub" when a request leaves it out. |
| `backup_keep` | `20` | How many `backups/` folders to keep. |
| `allowed_origins` | `[]` | Extension origins allowed to use the helper. Setup pins the one that ran it; empty allows any extension that has the token. |
| `blocks_pictures` | `true` | Keep a page and a picture of each Blocks program in `blocks-docs/` in the robot repo (and `robot-config/README.md`). See [Pictures of Blocks code](#pictures-of-blocks-code). |
| `robot_config` | `true` | Back up the Hub's robot configurations (`/sdcard/FIRST/*.xml` files whose root is `<Robot>`) into `robot-config/`, with the active one's name in `robot-config/active-config.txt`. |
| `picture_browser` | `""` | The browser to draw with. Empty finds Chrome, Edge, Chromium or Brave, then Firefox. |
| `picture_format` | `"svg"` | `svg`, `webp` or `png`. See [Picture formats](#picture-formats). Changing it redraws every picture at the next backup. |
| `picture_timeout_s` | `180` | How long one backup may spend drawing before it gives up on pictures. |
| `cache_dir` | `cache` | Where the copies of the Hub's Blocks editor files live (relative paths are inside the tool folder). Must be outside the robot repo. |

Testing hooks that students never set: `hub_host`, `hub_http_port`,
`hub_adb_port`, `adb_path`, `git_path`, `wifi_tool_dir`, `backups_dir`,
`helper_port`, `wifi_settle_s`, `hub_poll_tries`, `hub_poll_interval_s`,
`push_wait_s`, `command_timeout_s`, `repo_search_dirs` (where setup looks for
repos instead of the usual folders under your home folder).

## First-run setup and pairing

If `config.local.json` is missing, or its token or `code_repo_path` is missing
or wrong, the helper still starts, in **setup mode**: `/status` answers
`setupNeeded: true` with `setupProblem`, and everything else answers
`503 setup_needed`. The extension's setup page (`extension/onboarding.html`,
opened by the popup the first time) asks for the robot code folder, Wi-Fi
names and push choice, and sends them to `POST /setup`. The helper validates
them like a hand-written config, makes a token if there isn't a good one,
writes the file (mode 600 on macOS and Linux; a broken file is kept as
`config.local.json.bak`), pins the calling extension's origin in
`allowed_origins`, switches to normal mode without a restart, and returns the
token. Settings already in the file are kept.

Pinning is what makes the token safe to hand out: once set up, only the pinned
extension can call `POST /pair` to get the token back (after a reinstall or
cleared browser data), and any other extension origin gets
`403 not_paired`. To pair a different copy of the extension, start the helper
with `--pair`: the next extension to finish setup is added to
`allowed_origins` (the robot repo and token stay as they are), and pairing
closes again.

Chrome sends no `Origin` header on an extension's GET requests, so origin
checks only apply to requests that carry one; local programs could read
`config.local.json` anyway.

## HTTP API

The helper listens on `127.0.0.1:47821` only. It sends no CORS headers,
rejects any request whose `Host` is not `127.0.0.1:47821` or
`localhost:47821`, and rejects any `Origin` that is not a `chrome-extension://`
or `moz-extension://` page. Every POST needs the `X-FTC-Token` header, except
the setup calls described above.

| Endpoint | Does |
| --- | --- |
| `GET /status` | Helper online, Hub reachable, busy, and the last operation's result. `setupNeeded` (and `setupProblem`) in setup mode; `pairing` when started with `--pair`. `progress` while a sync, pull or restore runs: `{"kind", "steps", "step"}`, where `steps` is the plan (`joining_robot_wifi`, `copying`, `saving`, `joining_internet_wifi`, `getting_changes`, `pushing`, `back_to_robot_wifi`) and `step` the one running now; otherwise `null`. The popup shows these as live steps when the plan switches Wi-Fi. |
| `GET /setup` | What the setup page shows: Git repos found on this laptop (`path`, `name`, `remote`, `robot` when it looks like robot code), whether Git and adb are installed, Git's `user.name`, the Wi-Fi network joined now (`wifiNow`), and the saved Wi-Fi and push choices. Open in setup mode or `--pair`; otherwise needs the token. |
| `POST /setup` | `{"codeRepoPath"}` or `{"cloneUrl": "https://github.com/OWNER/REPO"}` (cloned next to this tool), plus optional `hubSsid`, `internetSsid`, `autoWifi`, `autoPush`. Writes the config and returns `{"token", "codeRepoPath"}`. Open in setup mode or `--pair`; otherwise needs the token. |
| `POST /pair` | `{"token"}` for the pinned extension origin only; `403 not_paired` otherwise. |
| `GET /commits` | Last 15 commits of the robot repo: `hash`, `time` (commit time in Unix seconds, shown in the popup as a date), `author` (the Git author name, shown as "by ...") and `message`. `?robot=<name>` lists only commits that changed that robot's folder, under its current or former names (404 `unknown_robot` for no such robot). |
| `GET /commits/<hash>/files` | The `.blk` and `.java` files that commit can restore, as paths inside the robot's folder (`blocks/X.blk`, `java/src/...`); a program's `.js` is not listed, it travels with its `.blk`. `?robot=<name>` picks the robot; it can be left out only when the repo has one robot (400 `pick_robot` otherwise). The robot's folder at that commit comes from `robots.json` as it was then, so backups from before a rename still list. |
| `POST /robots/assign` | The connected Hub (by its serial number) is `{"newRobot": name}`, a new robot, or `{"robot": name}`, a new Hub for a robot already in `robots.json`. Commits `robots.json` and `robots/README.md` only. 400 `bad_robot_name` for a name that's taken, was another robot's, or isn't a safe folder name. |
| `POST /robots/rename` | `{"from", "to"}`. Renames the robot and moves its folder, in one commit. Needs no Hub. A name that differs only in capital letters (400 `bad_robot_name`) or a folder already in `robots/` (409) is refused; if the commit fails, the folder and `robots.json` are put back. |
| `POST /sync` | Pull `blocks/` and `java/src/` from the Hub into the connected Hub's robot folder, commit, optionally push. The first Hub ever backed up becomes a robot named after the Hub; any other Hub not in `robots.json` is 409 `new_hub` (with `suggestedName` and `robots`) until `/robots/assign` says which robot it is. With more than one robot, the commit message starts with `"<robot>: "`. Answers `robot`. `blocksPrograms` (a list of Blocks program names) picks which Blocks programs are committed; `[]` means Java only. The extension sends the program open in the Blocks editor and the commit message becomes `"<program>: <note> - <status>"` (`"Java: ..."` for none). Leaving `blocksPrograms` out commits every Blocks program. |
| `POST /hub-status` | `{"blocksProgram": name or null}`. Compares that program and all of `java/src` on the Hub with the last commit, without committing: `onHub`, `matchesBackup` and `lastBackup` (`hash`, `time`). Also `robot`: `{"name", "known": true}`, or for a Hub not in `robots.json` `{"name": null, "known": false, "suggestedName", "robots"}` (and nothing matches a backup). Also `github.unpushed`: how many commits on this branch are not on `origin` yet, counted against `origin/<branch>` as of the last push or fetch (no network); `null` when the branch was never pushed or there is no `origin`. The popup turns these into the heat level. Needs the token. A sync or restore waits for a running check instead of answering `busy`. |
| `POST /pull` | "Get latest changes from GitHub". `{"autoWifi", "hubSsid", "internetSsid"}` like `/sync`. Fetches the current branch from `origin` and rebases this laptop's unpushed commits onto it (switching to the internet Wi-Fi and back when `autoWifi` is on), then answers `newBackups`: how many commits came from `origin`. A conflict is aborted and leaves the repo as it was (502 `pull_failed`); no `origin` is 409 `pull_failed`. |
| `POST /restore` | Push the picked files from a commit back to the Hub as `<prefix>_<name>`, renaming Java classes. An empty `newName` keeps the original names (for a new or wiped Hub). Files come from the connected Hub's robot folder at that commit. `robot` (the robot whose backup was picked) must be the connected Hub's robot (409 `wrong_robot` otherwise); a Hub not in `robots.json` is 409 `new_hub`. |

Errors always look like
`{"success": false, "error": "<what went wrong>", "code": "<code>"}` with codes
`unauthorized`, `bad_origin`, `bad_request`, `busy`, `hub_unreachable`,
`adb_failed`, `git_failed`, `unknown_commit`, `name_collision`, `push_failed`, `program_not_found`,
`pull_failed`, `new_hub`, `wrong_robot`, `pick_robot`, `unknown_robot`, `bad_robot_name`,
`bad_robots_file`, `not_found` and `internal_error`. The `error` text carries the real adb or git
message.

## Robot repo layout

```text
robots.json              which Control Hubs (by serial number) are which robot
robots/
  README.md              the list of robots
  <robot name>/
    blocks/              .blk and .js of each Blocks program
    java/src/            OnBot Java
    blocks-docs/         pages of Blocks programs (blocks_pictures)
    robot-config/        robot configurations (robot_config)
```

A Hub is known by its serial number (`getprop ro.serialno`), which stays the
same when the Hub is renamed. Its name, used for a new robot's name, is read
from the Hub's `/js/rcInfo.json`; that file also holds the Hub's Wi-Fi
password, so only its `deviceName` is kept. A robot keeps its `formerNames`,
which no other robot may take, so its older backups can still be found
(looked up by name first, then by Hub, since a Hub can move between robots).
When two laptops both changed `robots.json` before pulling, the rebase that
gets teammates' backups combines the two lists (a robot in both keeps every
Hub either listed) instead of stopping on the conflict; any other conflict
still stops it.

## What sync guarantees

* If either adb pull fails, nothing is committed.
* With `blocksPrograms`, only those Blocks programs' `.blk` and `.js` change in
  the commit; every other Blocks program stays as last committed. A named
  program that is not on the Hub stops the sync (404 `program_not_found`).
* Files deleted on the Hub are deleted in the commit.
* Only the connected Hub's robot folder, `robots.json` and
  `robots/README.md` are committed. Other robots' folders are left alone.
* Only programs (plus, with the options on, `robot-config/` and
  `blocks-docs/`) are committed: the `.blk` and `.js` files at the top of
  `blocks/`, and `java/src/` minus `*.tmp` files. The Hub's other files are
  skipped: `clipboard.xml` and `projectslock/` in `blocks/`, and `build/`,
  `lib/`, `srcBackups/` and the rest of `java/`, which are never pulled.
* Other files in the robot repo, staged or not, are left alone. `backups/`
  lives outside the robot repo.
* Before pulling, the helper checks that adb's link to the Hub works
  (`adb get-state`). A stale link left after the Wi-Fi drops or the Hub
  restarts ("device offline") is reconnected once; if it is still offline,
  sync stops with `adb_failed` and asks you to restart the Hub.
* No Hub changes means `committed: false` and no empty commit.
* A failed push still returns 200 with `pushed: false` and `pushError`, since
  the local commit is safe.
* Before pushing, the helper fetches the branch from `origin` and rebases this
  laptop's unpushed commits onto it (`--autostash`), so backups another laptop
  pushed are kept. A branch that is not on `origin` yet is simply pushed. If
  the rebase stops on a conflict, it is aborted, the repo is left exactly as
  it was, and the push fails with `pushed: false` and an explanation. After a
  rebase, `commitHash` is the new hash.
* Pushes run with no terminal prompt, so Git must already have saved
  credentials for the robot repo's `origin`.
* Pictures of Blocks code never stop a backup. If drawing fails, the backup
  is committed without the missing pictures and the result's `pictures` says
  why; the missing ones are drawn at the next backup.

## Pictures of Blocks code

With `blocks_pictures` on (the default), every backup also keeps these in the
robot repo, so anyone can read Blocks code on GitHub without a Control Hub:

* `blocks-docs/pictures/<program>.svg`: the program's blocks, drawn like the
  editor's **Download Image of Blocks** button draws them (`.webp` or `.png`
  with `picture_format`).
* `blocks-docs/<program>.md`: the program's page. Its type (TeleOp,
  Autonomous), group, whether it shows on the Driver Station, a link to its
  `.blk`, the devices it uses, its functions, the Java it calls, the notes
  written in its blocks (comment blocks and right-click **Add Comment** notes),
  and its picture. A program named `README` gets `README (program).md`.
* `blocks-docs/README.md`: the list of programs, which GitHub shows when the
  folder is opened. When programs call Java, it ends with **Java used by
  Blocks programs**: each class, the methods called, and the programs that call
  them, so a student changing a class knows which programs to test.

One page per program matches how backups work: a backup changes only the
pages of programs that changed, each page has its own history on GitHub, and
two laptops backing up different programs don't edit the same file.

**Java it calls.** Each **call Java method** block (the team's `@ExportToBlocks`
methods) saves the class's full name, the method and its description. The page
lists each method once, with that description, linked to the line that declares
it: `java/src/<package folders>/<Class>.java`, which every backup includes. A
class that isn't there (built in Android Studio, or from a library) is listed
without a link. The `@ExportToBlocks` description the block starts with as its
own note is shown with the method, not again under the notes.

The pages are cheap text, so they are rewritten at every backup. A page whose
program, Java and configuration didn't change comes out the same, so git sees
no change. Line links stay right when the Java file changes.

How the pictures are made (`scripts/blocks_pictures.py`,
`scripts/blocks_draw.js`):

1. While the laptop is on the Hub's Wi-Fi, the helper copies the Blocks editor's
   own files from the Hub: the scripts and style sheets `FtcBlocks.html` lists,
   and `/hardware`, the Hub's list of configured devices. The full copy happens
   once per helper run; later backups refresh only `/hardware`. The copies go in
   `cache/blocks-editor/`, so drawing works off the Hub too, and they always
   match the team's SDK version.
2. Only new or changed programs (and programs with no picture yet) are drawn.
   For each drawing the helper starts a small separate server on a free port
   (`http://127.0.0.1:<random port>/draw/<job>/`) that serves only a page
   loading those editor files and `blocks_draw.js`, and opens it in a hidden
   (headless) browser with a throwaway profile. The page draws each `.blk` file
   read-only and posts the picture back. The job id is random, and the server
   closes when the drawing is done. Because it is a different origin from the
   helper, the editor's JavaScript can't read or use the helper's endpoints.
   A changed program that can't be drawn loses its old picture, so a picture
   never shows older code.
3. A device that isn't in the Hub's active configuration shows the name saved
   in the program (the editor would show the first configured device instead).
4. A program deleted from the Hub loses its page and picture in the same commit.

With `robot_config` on, `robot-config/README.md` lists the active
configuration's devices (name, type, hub, port), with the other configurations
folded away, and program pages put a ⚠️ next to any device the active
configuration doesn't have. The helper copies each configuration with
`adb pull` and asks the Hub for the active name the way the Blocks editor does
(`POST /get_config_name`). If either step fails, the backup goes on and the
repo's copies stay as they were. Configurations are backed up only; restore
doesn't put them back on the Hub.

The `POST /sync` result has `pictures`: `{"drawn": [names], "failed": {name:
reason}, "skipped": reason or null}`, or `null` when pictures are off.

### Picture formats

Every edited program adds a new picture to the repo's history, so the format
decides how fast the repo grows. Measured with one team's 19 programs (git's
compressed size):

| `picture_format` | First backup | Editing 4 programs adds | Notes |
|---|---|---|---|
| `svg` (default) | 0.12 MB | 1 KB | Text, so git stores only what changed. Sharp at any zoom. |
| `webp` | 2.6 MB | 0.3 MB | Lossy (quality 80): very slightly soft up close. |
| `png` | 8.2 MB | 1 MB | |

An SVG's words are drawn with the viewer's fonts. Pictures ask for Arial, then
fonts with Arial's exact letter widths (Arimo, Liberation Sans), which Windows,
macOS, most Linux computers and Chromebooks have. On a device with none of them,
such as some Android phones, text can run slightly past the edge of its block.
Pick `webp` if that matters to the team.

## What restore guarantees

* Only the connected Hub's robot's files, never another robot's.
* Only the picked files, only from `blocks/` and `java/src/`, each to its
  matching Hub folder. A picked `.blk` brings its `.js` from the same commit,
  under the same new name, because the Hub runs a Blocks program from its
  `.js`. The `.js` does not mention the program's name, so it needs no edits.
* If any target name already exists on the Hub, nothing is pushed (409
  `name_collision`). This holds with an empty prefix too, so keeping the
  original names can never replace a program.
* Every restored class `X` becomes `<prefix>_X` in the code and comments of
  all restored files, and `@Autonomous`/`@TeleOp` names get `<prefix> ` in
  front. Other string literals, such as hardware-map names, are left alone.
* Collision checks ignore case, because the Hub's storage does.

## Browser extension details

* One `extension/` folder loads in both browsers; Chrome ignores the
  Firefox-only `browser_specific_settings` key without a warning.
* The extension asks only for `storage` and for `http://127.0.0.1:47821/*`.
  Opening the Hub's page in a tab needs no permission.
* The popup has two tabs, **Back up** and **Get old code back**, so each shows
  only its own fields; it opens on Back up (or on Get old code back when a
  restore was still running when it closed). Above them is one connection light
  (Helper not running / Robot not connected / Connected to <robot name>, or
  Connected to a new Hub). The robot name comes from `/status`, which the popup
  polls every 3 s, so it changes as soon as the laptop joins another robot's
  Hub; a Back Up sends the robot it showed, and the helper refuses (409
  `wrong_robot`) if the Hub is another robot's by then. Back up shows
  what will be backed up and its heat level,
  **What did you change?** (the commit note), **How well does it work?** (Works
  on robot, Not tested yet, In progress: sent as `tested on bot`,
  `compiles only`, `untested draft`) and **Back Up**. Results show in a box
  under the button; the full log is under **More options**, with the helper
  token, **Push to GitHub after each backup**, Wi-Fi switching and the
  Helper/Hub badges.
* Until setup is done (setup mode, no token, or another extension is
  paired), the popup shows only a **Start setup** card and **More options**,
  and the very first time it opens the setup page by itself. It doesn't use a
  background script for this, because Chrome flags MV3 `background.scripts`
  (which Firefox needs) as a manifest error.
* With no token, or after a `401`, the popup asks `POST /pair` for the token
  once, then retries the request.
* The popup polls `GET /status` every 3 seconds. Back Up is disabled while the
  note is blank, the token is missing, the helper is offline, or another
  operation is running. The note and status are kept as a draft if the popup
  closes before you back up.
* **Get old code back** lists the last 15 commits by date. The picked
  commit's note is shown in a card under the list (with its status, program,
  author and time), then the
  `.blk` and `.java` files of the picked commit. The open Blocks program is
  ticked and scrolled into view; **Select all** ticks them all. **Restore as a
  copy** uses a prefix that defaults to the commit's date, like `Dec16_743pm`.
  Under **Advanced**, the prefix can be changed, and **Keep original names**
  sends an empty prefix. Restore asks for an inline confirm, never a browser
  dialog.
* The extension also has host access to `http://192.168.43.1:8080/*`. It
  reads the Hub tab's address to find the open Blocks program
  (`?page=FtcBlocks.html?project=<name>`), and two content scripts run in the
  Blocks editor (`FtcBlocks.html`): `editor_main.js` runs in the page's own
  JavaScript world and compares `getCurrentBlkFileContent()` with
  `savedBlkFileContent` (the editor's own unsaved-changes check) after each
  change and save, and shows the **Not saved** label; `editor_bridge.js`
  passes the answer to the popup. Neither saves nor changes any blocks.
* If the popup closes during a sync or restore (it does when you click back
  into the Hub page), reopening it shows a spinner until the helper finishes,
  then the result from `lastOperation`.
* The token is stored in the browser's extension storage on that laptop only.
