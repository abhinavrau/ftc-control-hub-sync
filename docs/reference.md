# Reference: config, API and guarantees

The details behind the [README](../README.md). Students don't need this page to
use the tool; it's for mentors, curious students and anyone changing the code.

## Config keys (`config.local.json`)

| Key | Default | Meaning |
| --- | --- | --- |
| `helper_token` | required | At least 24 characters. Same value goes in the extension. |
| `code_repo_path` | required | The robot code repo. |
| `auto_wifi` | `false` | Default for the extension's auto-switch toggle. |
| `hub_ssid`, `internet_ssid` | `""` | Default Wi-Fi names. |
| `macos_wifi_device` | `en0` | Wi-Fi interface for `networksetup`. |
| `auto_push` | `false` | Default for "Push to GitHub" when a request leaves it out. |
| `backup_keep` | `20` | How many `backups/` folders to keep. |
| `allowed_origins` | `[]` | Optional: pin exact extension origins. |

Testing hooks that students never set: `hub_host`, `hub_http_port`,
`hub_adb_port`, `adb_path`, `git_path`, `wifi_tool_dir`, `backups_dir`,
`helper_port`, `wifi_settle_s`, `hub_poll_tries`, `hub_poll_interval_s`,
`push_wait_s`, `command_timeout_s`.

The helper refuses to start if the token is missing, too short or still the
placeholder, or if `code_repo_path` is not a Git repo or is this tool's repo.

## HTTP API

The helper listens on `127.0.0.1:47821` only. It sends no CORS headers,
rejects any request whose `Host` is not `127.0.0.1:47821` or
`localhost:47821`, and rejects any `Origin` that is not a `chrome-extension://`
or `moz-extension://` page. Every POST needs the `X-FTC-Token` header.

| Endpoint | Does |
| --- | --- |
| `GET /status` | Helper online, Hub reachable, busy, and the last operation's result. |
| `GET /commits` | Last 15 commits of the robot repo: `hash`, `time` (commit time in Unix seconds, shown in the popup as a date), `author` (the Git author name, shown as "by ...") and `message`. |
| `GET /commits/<hash>/files` | The `.blk` and `.java` files that commit can restore (a program's `.js` is not listed; it travels with its `.blk`). |
| `POST /sync` | Pull `blocks/` and `java/src/` from the Hub, commit, optionally push. `blocksPrograms` (a list of Blocks program names) picks which Blocks programs are committed; `[]` means Java only. The extension sends the program open in the Blocks editor and the commit message becomes `"<program>: <note> - <status>"` (`"Java: ..."` for none). Leaving `blocksPrograms` out commits every Blocks program. |
| `POST /hub-status` | `{"blocksProgram": name or null}`. Compares that program and all of `java/src` on the Hub with the last commit, without committing: `onHub`, `matchesBackup` and `lastBackup` (`hash`, `time`). Also `github.unpushed`: how many commits on this branch are not on `origin` yet, counted against `origin/<branch>` as of the last push or fetch (no network); `null` when the branch was never pushed or there is no `origin`. The popup turns these into the heat level. Needs the token. A sync or restore waits for a running check instead of answering `busy`. |
| `POST /pull` | "Get teammates' backups". `{"autoWifi", "hubSsid", "internetSsid"}` like `/sync`. Fetches the current branch from `origin` and rebases this laptop's unpushed commits onto it (switching to the internet Wi-Fi and back when `autoWifi` is on), then answers `newBackups`: how many commits came from `origin`. A conflict is aborted and leaves the repo as it was (502 `pull_failed`); no `origin` is 409 `pull_failed`. |
| `POST /restore` | Push the picked files from a commit back to the Hub as `<prefix>_<name>`, renaming Java classes. An empty `newName` keeps the original names (for a new or wiped Hub). |

Errors always look like
`{"success": false, "error": "<what went wrong>", "code": "<code>"}` with codes
`unauthorized`, `bad_origin`, `bad_request`, `busy`, `hub_unreachable`,
`adb_failed`, `git_failed`, `unknown_commit`, `name_collision`, `push_failed`, `program_not_found`,
`pull_failed`, `not_found` and `internal_error`. The `error` text carries the real adb or git
message.

## What sync guarantees

* If either adb pull fails, nothing is committed.
* With `blocksPrograms`, only those Blocks programs' `.blk` and `.js` change in
  the commit; every other Blocks program stays as last committed. A named
  program that is not on the Hub stops the sync (404 `program_not_found`).
* Files deleted on the Hub are deleted in the commit.
* Only programs are committed: the `.blk` and `.js` files at the top of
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

## What restore guarantees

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
  (Helper not running / Robot not connected / Connected to robot). Back up shows
  what will be backed up and its heat level,
  **What did you change?** (the commit note), **How well does it work?** (Works
  on robot, Not tested yet, In progress: sent as `tested on bot`,
  `compiles only`, `untested draft`) and **Back Up**. Results show in a box
  under the button; the full log is under **More options**, with the helper
  token, **Push to GitHub after each backup**, Wi-Fi switching and the
  Helper/Hub badges.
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
