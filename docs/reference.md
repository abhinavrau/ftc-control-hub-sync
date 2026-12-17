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
or `moz-extension://` page. Both POSTs need the `X-FTC-Token` header.

| Endpoint | Does |
| --- | --- |
| `GET /status` | Helper online, Hub reachable, busy, and the last operation's result. |
| `GET /commits` | Last 15 commits of the robot repo. |
| `GET /commits/<hash>/files` | The `.blk` and `.java` files that commit can restore (a program's `.js` is not listed; it travels with its `.blk`). |
| `POST /sync` | Pull `blocks/` and `java/src/` from the Hub, commit `"<note> - <status>"`, optionally push. |
| `POST /restore` | Push the picked files from a commit back to the Hub as `<prefix>_<name>`, renaming Java classes. |

Errors always look like
`{"success": false, "error": "<what went wrong>", "code": "<code>"}` with codes
`unauthorized`, `bad_origin`, `bad_request`, `busy`, `hub_unreachable`,
`adb_failed`, `git_failed`, `unknown_commit`, `name_collision`, `push_failed`,
`not_found` and `internal_error`. The `error` text carries the real adb or git
message.

## What sync guarantees

* If either adb pull fails, nothing is committed.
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
* Pushes run with no terminal prompt, so Git must already have saved
  credentials for the robot repo's `origin`.

## What restore guarantees

* Only the picked files, only from `blocks/` and `java/src/`, each to its
  matching Hub folder. A picked `.blk` brings its `.js` from the same commit,
  under the same new name, because the Hub runs a Blocks program from its
  `.js`. The `.js` does not mention the program's name, so it needs no edits.
* If any target name already exists on the Hub, nothing is pushed (409
  `name_collision`).
* Every restored class `X` becomes `<prefix>_X` in the code and comments of
  all restored files, and `@Autonomous`/`@TeleOp` names get `<prefix> ` in
  front. Other string literals, such as hardware-map names, are left alone.
* Collision checks ignore case, because the Hub's storage does.

## Browser extension details

* One `extension/` folder loads in both browsers; Chrome ignores the
  Firefox-only `browser_specific_settings` key without a warning.
* The extension asks only for `storage` and for `http://127.0.0.1:47821/*`.
  Opening the Hub's page in a tab needs no permission.
* The popup polls `GET /status` every 3 seconds. Sync is disabled while the
  note is blank, the token is missing, the helper is offline, or another
  operation is running. The note and status are kept as a draft if the popup
  closes before you sync.
* The restore drawer lists the last 15 commits, then the `.blk` and `.java`
  files of the picked commit (none ticked). The prefix defaults to
  `Restored_<hash>`. Restore asks for an inline Confirm, never a browser
  dialog.
* If the popup closes during a sync or restore (it does when you click back
  into the Hub page), reopening it shows a spinner until the helper finishes,
  then the result from `lastOperation`.
* The token is stored in the browser's extension storage on that laptop only.
