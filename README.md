# 🤖 FTC Control Hub Sync & Backup

**Never lose working robot code again.** One click saves every Blocks and
OnBot Java program on your Control Hub into Git, with a note about what you
changed. Another click brings an old version back onto the Hub, side by side
with what's there now.

<p align="center">
  <img src="docs/images/popup-sync.png" alt="The extension popup: Connected to robot, Backing up MecanumTeleOp plus all Java, a note about what changed, Works on robot picked, and a blue Back Up button" width="340">
</p>

## 📺 Watch it first

| Video | What it shows |
| --- | --- |
| **[How to use it](docs/videos/tutorial.mp4)** (4 min, for students) | Your first backup, catching a change you forgot to save, getting an old version back, OnBot Java, and tips for power users. One program, `MecanumTeleOp`, all the way through. |
| **[Set it up](docs/videos/setup.mp4)** (3 min, for mentors, once per laptop) | Checking Python, Git and adb, getting the code, making the config file and token, starting the helper, adding the extension, and pasting the token. |

<!-- To play the videos right on this page: edit README.md on github.com, drag each
     .mp4 from docs/videos into the editor, and GitHub turns it into a
     https://github.com/user-attachments/... link that plays inline. -->

---

## Why you want this

You know the story. Your autonomous scored 40 points on Saturday. On Tuesday
someone "just tweaked one number", and now the robot drives into the wall. The
Control Hub only keeps the **latest** copy of each program, so Saturday's
version is gone.

This tool fixes that:

| Without it | With it |
| --- | --- |
| The Hub keeps only the newest copy | Every sync is a saved snapshot in Git |
| "Who changed this, and why?" | Each snapshot has a note and a test status |
| Old code is gone after a bad save | Pick any snapshot and restore the files you want |
| Backups mean copying files by hand | One button in your browser |

You keep coding exactly the way you do now, in the Hub's own Blocks and OnBot
Java editors. This tool just adds **Save** and **Undo** on top.

## How it works

There are three pieces. Two of them run on your laptop.

```mermaid
flowchart LR
    subgraph laptop["💻 Your laptop"]
        ext["🧩 Browser extension<br/>(the popup you click)"]
        helper["🐍 Helper<br/>local_helper.py"]
        repo[("📁 Robot code repo<br/>(Git)")]
    end
    hub["🤖 Control Hub<br/>Blocks + OnBot Java"]
    gh["☁️ GitHub"]

    ext -- "Sync / Restore" --> helper
    helper -- "adb over the Hub's Wi-Fi" --> hub
    helper -- "git commit" --> repo
    repo -. "git push (optional)" .-> gh
```

* **The browser extension** is the button panel. It only talks to the helper on
  your own laptop.
* **The helper** is a small Python program you leave running in a terminal
  window. It does the real work: copies files off the Hub with `adb`, then
  saves them with `git`.
* **The robot code repo** is your team's Git repository for robot code. It's a
  different repo from this one, so your robot's history stays clean.

### What happens when you click Back Up

```mermaid
sequenceDiagram
    actor You
    participant Ext as 🧩 Extension
    participant Helper as 🐍 Helper
    participant Hub as 🤖 Control Hub
    participant Repo as 📁 Robot repo
    participant GH as ☁️ GitHub

    You->>Ext: Say what you changed, pick how well it works, click Back Up
    Ext->>Hub: Which Blocks program is open? Is it saved?
    Ext->>Helper: Sync request for that program
    Helper->>Hub: Is the Hub there?
    Helper->>Hub: adb pull blocks/ and java/src/
    Hub-->>Helper: Your programs
    Helper->>Repo: Commit the open Blocks program + all Java<br/>as "LogGamepad: note - status"
    opt Push to GitHub is ticked
        Helper->>GH: git push
    end
    Helper-->>Ext: Done
    Ext-->>You: ✅ Backed up at 7:43 PM
```

If copying from the Hub fails partway, **nothing is committed**, so a
half-copied mess never ends up in your history.

### What gets backed up

* **Blocks:** only the program open in the Hub's Blocks editor. Other Blocks
  programs stay as they were in their last backup, so one person's sync never
  sweeps up someone else's half-finished work.
* **Java:** all of your OnBot Java code, every time. Java files use each
  other, so they are saved together.
* No Blocks program open (say you're in OnBot Java)? Then Back Up saves Java only.

The popup tells you what it will save and how it compares with the last backup:

```text
Backing up: LogGamepad + all Java
✓ LogGamepad: backed up Tue, Dec 16, 7:43 PM
● All Java: changed since the backup on Tue, Dec 16, 7:43 PM
```

**Forgot to click Save?** The Hub only has what you saved. When the open Blocks
program has unsaved changes, an orange **● Not saved** label appears next to
the editor's Save button, and the popup warns you before you back up. Click
**Save OpMode** in the Blocks editor first, so the backup has your latest blocks.

Each Blocks program is two files: `LogGamepad.blk` (your blocks) and
`LogGamepad.js` (made by the editor when you save; it's what the robot runs).
Both are backed up and restored together.

<p align="center">
  <img src="docs/images/popup-synced.png" alt="The popup after a backup: a green box says Backed up, MecanumTeleOp + all Java, and both status lines say backed up" width="340">
</p>

### What happens when you Restore

Restoring **never overwrites** what's on the Hub. It copies the old files back
under a new name, so the old and new versions sit side by side and you can
test the old one. Versions are listed by when they were synced, like
**Tue, Dec 16, 7:43 PM**, and the new name starts with that date, so everyone
can tell which copy is which.

```mermaid
flowchart TD
    A["Open 'Get an old version back'"] --> B["Pick a backup by date<br/>(last 15 backups)"]
    B --> C["Tick the programs you want back<br/>(the open one is ticked for you)"]
    C --> D["Click 'Restore as a copy'<br/>new name starts with the backup's date, like Dec16_743pm"]
    D --> E{"Any of those names<br/>already on the Hub?"}
    E -- "Yes" --> F["❌ Stop. Nothing is copied.<br/>Change the prefix under Advanced."]
    E -- "No" --> G["✅ Copy files to the Hub<br/>with the new names"]
    G --> H["Java class names and OpMode names<br/>get the prefix too, so it still builds"]
```

For example, restoring `AutoBlue.java` with the prefix `Dec16_743pm`
gives you:

```java
// Before (from the old snapshot)
@Autonomous(name = "Auto Blue")
public class AutoBlue extends LinearOpMode { ... }

// After (the new file on the Hub: Dec16_743pm_AutoBlue.java)
@Autonomous(name = "Dec16_743pm Auto Blue")
public class Dec16_743pm_AutoBlue extends LinearOpMode { ... }
```

Your hardware-map names like `"leftDrive"` are left alone, so the restored
OpMode still finds your motors. Build it in OnBot Java, and it shows up on the
Driver Station as **Dec16_743pm Auto Blue**.

### Setting up a new Control Hub

A new or wiped Hub has none of your programs. In **Get an old version back**,
pick the newest backup, click **Select all**, open **Advanced**, and tick
**Keep original names**. Your
programs go back on the Hub under their real names. This still never replaces
anything: if any of those names is already on the Hub, nothing is copied.

<p align="center">
  <img src="docs/images/popup-restore.png" alt="Get an old version back: a backup picked by date, MecanumTeleOp ticked, and a yellow box asking to confirm restoring it as a dated copy" width="340">
</p>

---

## One-time setup (per laptop)

Plan on about 20 minutes. A mentor can do this once for each team laptop.

### Step 1: Install Python, Git and adb

You need **Python 3.10 or newer**, **Git**, and **adb** (Android Platform
Tools, which talks to the Hub). Pick your laptop:

<details>
<summary><b>🪟 Windows</b></summary>

Open **PowerShell** and run:

```powershell
winget install Python.Python.3.12
winget install Git.Git
winget install Google.PlatformTools
```

Close PowerShell and open a new one so it finds the new programs. On Windows,
type `py` wherever this README says `python3`.

</details>

<details>
<summary><b>🍎 macOS</b></summary>

Install [Homebrew](https://brew.sh) if you don't have it, then in
**Terminal**:

```bash
brew install python git
brew install --cask android-platform-tools
```

</details>

<details>
<summary><b>🎩 Fedora Linux</b></summary>

```bash
sudo dnf install python3 git android-tools
```

</details>

Check that all three work:

```bash
python3 --version     # 3.10 or higher
git --version
adb version
```

> **Chromebook?** Not supported yet. It's on the list for later.

### Step 2: Get the code

You need **two** repos on the laptop: this tool, and your team's robot code
repo.

```bash
git clone https://github.com/abhinavrau/ftc-control-hub-sync.git
git clone https://github.com/YOUR-TEAM/YOUR-ROBOT-CODE.git
```

Then push once to the robot code repo by hand (or run `git fetch`). If Git asks
you to sign in, do it now. The helper can't type a password for you later, so
it needs Git to remember you.

### Step 3: Make your config file

In the `ftc-control-hub-sync` folder, copy the example config:

```bash
cp config.local.example.json config.local.json      # macOS / Fedora
copy config.local.example.json config.local.json    # Windows
```

Make a secret **token**. This is a password the extension and the helper share,
so random websites can't talk to your helper:

```bash
python3 -c "import secrets; print(secrets.token_hex(16))"
```

Open `config.local.json` in any text editor and fill in two things:

```json
{
    "helper_token": "paste-the-token-you-just-made",
    "code_repo_path": "C:/Users/you/robotics/team-robot-code"
}
```

`code_repo_path` is the folder of your **robot code** repo from Step 2.
Forward slashes work on Windows too. Keep the other lines as they are for now.

### Step 4: Start the helper

```bash
python3 scripts/local_helper.py
```

Leave this window open while you work. If something's wrong with the config,
the helper tells you what and stops.

### Step 5: Add the browser extension

<details open>
<summary><b>Chrome or Edge</b></summary>

1. Go to `chrome://extensions` (or `edge://extensions`).
2. Turn on **Developer mode** (top right).
3. Click **Load unpacked** and pick the `extension` folder.
4. Click the puzzle-piece icon and **pin** FTC Control Hub Sync.

</details>

<details>
<summary><b>Firefox (140 or newer)</b></summary>

1. Go to `about:debugging#/runtime/this-firefox`.
2. Click **Load Temporary Add-on** and pick `extension/manifest.json`.

⚠️ Firefox removes temporary add-ons when it restarts, so you'll need to load
it again each time. A permanent install needs the extension to be signed by
Mozilla, which hasn't been done yet.

</details>

### Step 6: Paste the token

Click the extension's icon. The first time, **More options** is already open:
paste the **same token** from Step 3 into **Helper token**. The light at the
top turns green and says **Connected to robot** (when you're on the Hub's
Wi-Fi and the helper is running).

🎉 You're set up.

---

## Everyday use

1. Start the helper (`python3 scripts/local_helper.py`) if it isn't running.
2. Join the Hub's Wi-Fi and code like normal.
3. When you reach a good stopping point, click **Save OpMode** in the editor,
   keep the Blocks program you worked on open, and click the extension's icon:
   * Check the **Backing up** line names your program.
   * Under **What did you change?**, write a few words, like
     `Slowed arm near the top`.
   * Under **How well does it work?**, pick one.
   * Click **Back Up**.
4. A green box means it's saved.

Back up often. Before a big change, after something works, and always before
you leave the build room.

The popup keeps the everyday controls in front. Everything else is folded away:
**Get an old version back** (restore), and **More options** (helper token,
**Push to GitHub after each backup**, automatic Wi-Fi switching, connection
details and the activity log).

### Pick an honest test status

| In the popup | Saved in Git as | Use it when |
| --- | --- | --- |
| **Works on robot** | `tested on bot` | You ran it on the real robot and it did what you wanted. |
| **Not tested yet** | `compiles only` | It builds, but nobody has tried it on the robot yet. |
| **In progress** | `untested draft` | Work in progress. It might not even build. |

Future you, hunting for "the last version that actually worked", will thank
you.

### Optional: let the helper switch Wi-Fi for you

The Hub has its own Wi-Fi with no internet, but pushing to GitHub needs
internet. If you tick **Switch Wi-Fi automatically** under More options and fill in
both Wi-Fi names, the helper hops networks for you:

```mermaid
flowchart LR
    A["📶 Hub Wi-Fi<br/>pull code with adb"] --> B["💾 Commit<br/>(no network needed)"]
    B --> C["🌐 Internet Wi-Fi<br/>git push"]
    C --> D["📶 Back to Hub Wi-Fi"]
```

Join both networks once by hand first, so the laptop remembers their
passwords. Wi-Fi switching is off by default.

---

## Troubleshooting

| You see | Try this |
| --- | --- |
| **Helper not running** | The helper window isn't running. Start it: `python3 scripts/local_helper.py` (Setup Step 4). |
| **One-time setup: paste your team's helper token** | Paste the token under **More options** (Setup Step 6). |
| **Token mismatch** | The token under **More options** doesn't match `helper_token` in `config.local.json`. Copy it again. |
| **Robot not connected** | Join the Hub's Wi-Fi, and make sure the Hub is powered on. |
| **reports it as not ready** or **device offline** | The laptop's link to the Hub went stale (the Wi-Fi dropped or the Hub restarted). Turn the Hub off and on, rejoin its Wi-Fi, and sync again. |
| **Already backed up. Nothing changed since last time.** | Nothing changed since your last backup, so there's nothing new to save. That's fine. |
| **Push to GitHub failed** | Your code is still saved on the laptop. Get on internet Wi-Fi, then push from a terminal, or back up again with Push ticked. |
| **Names already exist on the Hub** | A restore with that prefix was already done. Change the prefix under **Advanced**. |
| **● Not saved** in the Blocks editor | Click the editor's **Save OpMode** button. A backup saves what's saved on the Hub. |
| **Backing up: all Java** but you changed Blocks | Open your Blocks program in the Hub's Blocks editor, then reopen the popup. |
| **Not found on the Hub** | The program was renamed or deleted, or never saved. Save it in the Blocks editor and sync again. |
| **Busy** | Another sync or restore is still running. Wait for it to finish. |
| The popup closed during a sync | That's normal when you click the Hub page. Reopen the popup and it shows the result. |

Still stuck? The helper's terminal window prints the real `adb` or `git`
error. Show it to a mentor.

## What this tool never does

* ❌ Overwrite a program on the Hub. Restores use a new name, and even with
  **Keep original names** nothing is copied if a name is already there.
* ❌ Commit a half-copied backup. If any copy fails, nothing is committed.
* ❌ Touch other files in your robot repo. It only commits your programs in
  `blocks/` and `java/src/`.
* ❌ Save or change your blocks. It only reads whether they're saved.
* ❌ Listen to other computers. The helper only accepts connections from your
  own laptop, and it only does anything when the extension sends the right token.

## Words you'll see

| Word | Meaning |
| --- | --- |
| **Control Hub** | The robot's brain. It stores and runs your OpModes. |
| **OpMode** | One program you can pick on the Driver Station, like an autonomous or a TeleOp. |
| **Blocks / OnBot Java** | The two editors built into the Hub's web page. |
| **adb** | Android Debug Bridge. The Hub runs Android, and adb copies files to and from it. |
| **Repo** | A Git repository: a folder that remembers every saved version of its files. |
| **Commit** | One saved snapshot in Git, with a note. |
| **Push** | Upload your commits to GitHub so the whole team has them. |

---

## For mentors and developers

```
ftc-control-hub-sync/
├── scripts/
│   ├── local_helper.py     the helper (Python 3.10+, standard library only)
│   └── hub_smoke.py        real-Hub test session
├── extension/              Manifest V3 popup for Chrome and Firefox
├── tests/                  pytest suite with a fake Hub (no Control Hub needed)
├── docs/                   reference, development notes, screenshots
├── config.local.example.json
└── backups/                ignored: raw pull per sync, newest 20 kept
```

* [Reference](docs/reference.md): every config key, the helper's HTTP API,
  and exactly what sync and restore guarantee.
* [Development and testing](docs/development.md): running the tests (no Hub
  needed), CI, and the real-Hub session.
* [Firefox manual checklist](extension/FIREFOX_CHECKLIST.md).

The helper keeps a raw copy of each pull in `backups/` (newest 20), in this
tool's folder, as a safety net outside Git.
