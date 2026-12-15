# FTC Control Hub Sync & Backup

A small helper that runs on a student laptop and lets the browser extension
back up the Control Hub's Blocks and OnBot Java programs into the team's robot
code repo, and restore picked files from an old commit back onto the Hub.

This repo holds the tool. The team's robot code lives in its own repo, which
the helper commits into (`code_repo_path`). Built from the revised spec v1.1.

```
ftc-control-hub-sync/
├── scripts/
│   ├── local_helper.py     the helper daemon (Python 3.10+, standard library only)
│   └── hub_smoke.py        real-Hub test session
├── tests/                  pytest suite with a fake Hub (no Control Hub needed)
├── config.local.example.json
└── backups/                ignored: raw pull per sync, newest 20 kept
```

## Set up a laptop

You need Python 3.10 or newer, Git, and Android Platform Tools (`adb`) on your
PATH. Connect the laptop once to both the Hub's Wi-Fi and the pit hotspot so
the passwords are saved.

1. Clone this repo, and clone the team's robot code repo somewhere else.
2. Copy `config.local.example.json` to `config.local.json`.
3. Make a token and paste it into `helper_token` and into the extension's
   settings:

   ```
   python3 -c "import secrets; print(secrets.token_hex(16))"
   ```
4. Set `code_repo_path` to the robot repo folder (forward slashes work on
   Windows too).
5. Start the helper and leave the window open:

   ```
   python3 scripts/local_helper.py
   ```

The helper refuses to start if the token is missing, too short or still the
placeholder, or if `code_repo_path` is not a Git repo or is this tool's repo.

### Config keys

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

## API

The helper listens on `127.0.0.1:47821` only. It sends no CORS headers,
rejects any request whose `Host` is not `127.0.0.1:47821` or
`localhost:47821`, and rejects any `Origin` that is not a `chrome-extension://`
or `moz-extension://` page. Both POSTs need the `X-FTC-Token` header.

| Endpoint | Does |
| --- | --- |
| `GET /status` | Helper online, Hub reachable, busy, and the last operation's result. |
| `GET /commits` | Last 15 commits of the robot repo. |
| `GET /commits/<hash>/files` | The `.blk` and `.java` files that commit can restore. |
| `POST /sync` | Pull blocks/ and java/ from the Hub, commit `"<note> - <status>"`, optionally push. |
| `POST /restore` | Push the picked files from a commit back to the Hub as `<prefix>_<name>`, renaming Java classes. |

Errors always look like
`{"success": false, "error": "<what went wrong>", "code": "<code>"}` with codes
`unauthorized`, `bad_origin`, `bad_request`, `busy`, `hub_unreachable`,
`adb_failed`, `git_failed`, `unknown_commit`, `name_collision`, `push_failed`,
`not_found` and `internal_error`. The `error` text carries the real adb or git
message.

What sync guarantees:

* If either adb pull fails, nothing is committed.
* Files deleted on the Hub are deleted in the commit.
* Only `blocks/` and `java/` are committed; other files in the robot repo,
  staged or not, are left alone. `backups/` lives outside the robot repo.
* No Hub changes means `committed: false` and no empty commit.
* A failed push still returns 200 with `pushed: false` and `pushError`, since
  the local commit is safe.

What restore guarantees:

* Only the picked files, only from `blocks/` and `java/src/`, each to its
  matching Hub folder.
* If any target name already exists on the Hub, nothing is pushed (409
  `name_collision`).
* Every restored class `X` becomes `<prefix>_X` in the code and comments of
  all restored files, and `@Autonomous`/`@TeleOp` names get `<prefix> ` in
  front. Other string literals, such as hardware-map names, are left alone.
* Collision checks ignore case, because the Hub's storage does.

## Tests

```
python3 -m pip install pytest
python3 -m pytest
```

No Control Hub is needed. The tests fake the Hub at the three places the
helper touches it: a fake `adb` backed by a temp folder playing `/sdcard`, a
local TCP listener playing the Hub's port 8080, and fake `netsh`,
`networksetup` and `nmcli` that log their arguments and turn the fake Hub on
or off. Git is real, with a local bare repo as `origin`.

* `tests/test_unit.py`: validation, timestamps, backup pruning, the Java
  renamer (golden files in `tests/golden/rename/`).
* `tests/test_integration.py`: the helper over real HTTP against the fake Hub,
  one test or more per acceptance-checklist item.
* `tests/test_hub_smoke.py`: runs the real-Hub script against the fake Hub.
* `tests/test_recordings.py`: checks the fake adb against output recorded from
  a real Hub (skips until the first real-Hub session).

CI runs the suite on Windows, macOS and Ubuntu, plus Fedora in a container.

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
