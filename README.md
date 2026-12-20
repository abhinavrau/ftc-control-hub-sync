<p align="center">
  <img src="extension/icons/logo.svg" alt="The Salsanator: a smiling taco, half tortilla and half chrome robot with a red eye, inside two sync arrows" width="150">
</p>

<h1 align="center">Salsanator</h1>

<p align="center"><b><i>I'll be back(ed up).</i></b><br>
FTC Control Hub Sync &amp; Backup, made by the Taco Terminators</p>

**Never lose working robot code again.** Back up your Blocks and OnBot Java
programs from the Control Hub in one click, and get any old version back
when something breaks.

### 💾 Back up in one click

Type what you changed, pick how well it works, click **Back Up**.

<img src="docs/videos/preview-backup.gif" alt="Clip: the popup knows MecanumTeleOp is open; typing a note, picking Works on robot, clicking Back Up, and a green Backed up box" width="100%">

<sub>In the [full tutorial](#-full-videos) at 0:17.</sub>

### ⚠️ Forgot to save? It tells you

An orange **Not saved** tag shows in the Blocks editor, and the popup warns you
before you back up.

<img src="docs/videos/preview-unsaved.gif" alt="Clip: changing the speed to 0.5 shows an orange Not saved tag, the popup warns that MecanumTeleOp is not saved, and clicking Save OpMode clears it" width="100%">

<sub>In the [full tutorial](#-full-videos) at 0:59.</sub>

### ⏪ Get any old version back

Pick a backup by date, and it goes back on the Hub as a **copy**. Your current
program is never touched.

<img src="docs/videos/preview-restore.gif" alt="Clip: picking an older backup by date and who made it, restoring MecanumTeleOp as a copy, and opening the dated copy in the Blocks editor with speed back to 0.8" width="100%">

<sub>In the [full tutorial](#-full-videos) at 1:52.</sub>

Tick one box and every backup also goes to your team's GitHub, so the whole
team has it ([how](#-back-up-to-github-and-work-as-a-team)).

## 📺 Full videos

**▶️ How to use it** · 4 min · for students

https://github.com/user-attachments/assets/fb6d5633-a56c-4d15-9b04-af0b7651c244

0:17 Your first backup · 0:59 Change something (and forget to save) ·
1:52 Get an old version back · 2:43 OnBot Java · 3:13 Tips for power users

**▶️ Set it up** · 4 min · once per laptop and student (shown on a Mac)

https://github.com/user-attachments/assets/952b8cfc-c8de-4bbe-8203-848c4d007f91

0:16 Install the tools · 0:36 Sign in and get the code · 1:53 Make your config
file · 2:35 Start the helper · 2:48 Add the extension · 3:12 Paste the token

<!-- Maintainers: the players above are the user-attachments links GitHub made
     when docs/videos/tutorial.mp4 and setup.mp4 were dragged into the README
     editor on github.com. After re-recording, drag the new files in the same
     way and replace both links (and the setup video link in One-time setup).
     The clips are GIFs from scripts/make_readme_clips.py: they show one
     feature each, since the player always starts a video at 0:00. -->

## 👋 Where to next?

* **First time?** A mentor and each student do the [one-time setup](#-one-time-setup) (about 20 minutes).
* **Every practice:** [back up in 4 steps](#-back-up-in-4-steps).
* **Something broke?** [Get an old version back](#-get-an-old-version-back).
* **An error message?** See [Troubleshooting](#-troubleshooting).
* **New to Git words** like *repo*, *commit* and *push*? See [Words you'll see](#-words-youll-see).

---

## 💾 Back up in 4 steps

Do this every time you get something working, before a big change, and
before you leave the build room.

1. **Save in the editor.** Click **Save OpMode** in the Blocks editor (or
   Build in OnBot Java). The backup only gets what's saved on the Hub.
2. **Open the popup.** Keep your Blocks program open and click the extension's
   icon. It opens on the **Back up** tab. Check that the **Backing up** line
   names your program.
3. **Say what you did.** Under **What did you change?** write a few words,
   like `Slowed arm near the top`. Under **How well does it work?** pick one.
4. **Click Back Up.** A green box that says **Backed up** means it's saved. 🎉

<p align="center">
  <img src="docs/images/popup-synced.png" alt="The popup after a backup: both status lines say backed up, the heat level is Hot (two peppers), and a green box says Backed up at 9:57 PM: MecanumTeleOp + all Java" width="340">
</p>

### 🌶️ Heat levels: how safe is your code?

The box at the top of the popup shows a heat level. More peppers means your
code is in more places.

| Heat | Peppers | What it means | What to do |
| --- | --- | --- | --- |
| **Mild** | 1 | Changes are only on the robot. | Click **Back Up**. |
| **Hot** | 2 | Backed up on this laptop, but not on GitHub. | Fine for now. Tick **Push to GitHub** so the team has it too. |
| **Ghost Pepper** | 3 | Backed up on this laptop and on GitHub. | Nothing. You're fully synced. |

The popup checks GitHub as of the last time this laptop pushed or got
teammates' backups, so it works on the Hub's Wi-Fi with no internet.

> **Is the helper running?** The popup needs the helper window open on the
> laptop. If the popup says **Helper not running**, open a terminal in the
> `ftc-control-hub-sync` folder and run `python3 scripts/local_helper.py`
> (`py scripts/local_helper.py` on Windows).

### Pick an honest test status

| In the popup | Saved in Git as | Use it when |
| --- | --- | --- |
| ✅ **Works on robot** (green) | `tested on bot` | You ran it on the real robot and it did what you wanted. |
| 🤷 **Not tested yet** (yellow) | `compiles only` | It builds, but nobody has tried it on the robot yet. |
| 🚧 **In progress** (tan) | `untested draft` | Work in progress. It might not even build. |

Future you, hunting for "the last version that actually worked", will thank
you.

### Forgot to click Save?

When the open Blocks program has unsaved changes, an orange **● Not saved**
label shows up next to the editor's Save button, and the popup warns you
before you back up. Click **Save OpMode** first, then back up.

### What gets saved

* **Blocks:** the program that's open in the Blocks editor. Other Blocks
  programs are left alone, so you never back up a teammate's half-finished
  work by accident.
* **Java:** all of your OnBot Java code, every time, because Java files use
  each other.
* In OnBot Java with no Blocks program open? Then it saves Java only.

The popup shows what it will save and whether it changed since last time:

```text
Backing up: LogGamepad + all Java
✓ LogGamepad: backed up Tue, Dec 16, 7:43 PM
● All Java: changed since the backup on Tue, Dec 16, 7:43 PM
```

## ⏪ Get an old version back

Restoring **never overwrites** anything on the Hub. It puts the old version
on the Hub as a **copy**, with the backup's date in front of its name, so you
can test the old one next to the new one.

1. In the popup, click the **Get old code back** tab. Want a backup a teammate
   made on another laptop? Click **Get teammates' backups** first (see
   [working as a team](#rules-for-working-as-a-team)).
2. Pick a backup by its date, who made it, and its note (the last 15 are
   listed), like `Sat, Dec 19, 10:34 AM by Maya Lee - MecanumTeleOp: Slowed
   arm (Works on robot)`. Its whole note shows in a big box under the list,
   so you can check it's the right one.
3. Tick the programs you want. The one that's open is ticked for you.
4. Click **Restore as a copy**, then confirm.
5. Refresh the Hub's Blocks or OnBot Java page. Your copy is there, named
   like `Dec16_743pm_MecanumTeleOp`. On the Driver Station it shows up as
   **Dec16_743pm ...**

<p align="center">
  <img src="docs/images/popup-restore.png" alt="The Get old code back tab: Come with me if you want your code. A backup picked by date, its note Mecanum drive with gamepad 1 shown big with Works on robot, MecanumTeleOp ticked, and a yellow box asking to confirm restoring it as a dated copy" width="340">
</p>

Java copies build without changes: the tool renames the Java class and the
OpMode name for you, and leaves your hardware names like `"leftDrive"` alone.
[See an example](#restoring-a-java-file).

**New or wiped Control Hub?** Pick the newest backup, click **Select all**,
open **Advanced**, and tick **Keep original names**. All your programs go back
under their real names. It still never replaces anything: if any of those
names is already on the Hub, nothing is copied.

---

## 🤝 Back up to GitHub and work as a team

Backups start out only on the laptop. If that laptop is lost, broken or at
someone's house, so is your history. Turning on **Push to GitHub** sends every
backup to your team's repo on GitHub, where everyone can see it:

* 👀 **See every change.** GitHub's **Commits** page lists every backup with
  who made it, its note, its test status and its time. Click one to see exactly which lines
  changed, in green and red.
* 👥 **Work from any laptop.** Set up a second laptop with the same GitHub
  repo, and it can restore anything the first one backed up.
* 🛟 **Survive a dead laptop.** The code is safe on GitHub even if the laptop
  isn't.

### Turn it on in 5 steps

A mentor does steps 1 and 2 once. Each student does 3 to 5, once.

1. **Make the robot code repo.** On GitHub click **New repository**, name it
   something like `team-12345-robot-code`, pick **Private**, and tick **Add a
   README file**. This is a different repo from this tool. A free
   [GitHub Organization](https://docs.github.com/en/organizations) for the
   team is a good home for it.
2. **Invite your team.** In the repo, go to **Settings → Collaborators** (or
   add students to the organization) and add each student's GitHub username.
3. **Get your own GitHub account** at [github.com](https://github.com) and
   accept the invite. GitHub accounts are for ages 13 and up; a younger
   student backs up while a mentor is signed in, and those backups show the
   mentor's name.
4. **Sign in as yourself.** Log in to the laptop with **your own** laptop
   account, then in a terminal in the `ftc-control-hub-sync` folder:

   ```bash
   gh auth login                          # GitHub.com, HTTPS, "Yes" to Git, log in with a browser
   python3 scripts/use_my_github_name.py  # labels your backups with your GitHub name
   ```

   The helper pushes in the background and can't type a password, so the
   laptop has to remember you. The second command copies the name on your
   GitHub profile into Git, so every backup you make says **by** you.
5. **Tick the box.** In the popup, open **More options** and tick **Push to
   GitHub after each backup**.

Next backup, the green box says it was pushed. Open your repo on GitHub and
click **Commits** to see it.

> **The Hub's Wi-Fi has no internet.** Pushing needs internet, so a push made
> while you're on the Hub's Wi-Fi fails, but **your backup is still saved on
> the laptop**. Push later from a terminal (see below), or let the helper
> [switch Wi-Fi for you](#optional-let-the-helper-switch-wi-fi-for-you).

### Rules for working as a team

* **One Hub, many laptops is fine.** The Hub is the real copy of your code.
  Each laptop just saves snapshots of it.
* **Get teammates' backups before you restore.** The restore list only shows
  backups this laptop knows about. Click **Get teammates' backups** in **Get
  an old version back** to download the ones your teammates pushed from other
  laptops. It needs internet, so join a Wi-Fi network with internet first, or
  tick **Switch Wi-Fi automatically** and the helper hops over and back for you.
* **Pushing gets them too.** Before each push, the helper downloads your
  teammates' backups and puts yours on top, so pushes don't get rejected.
* **If two laptops changed the same lines,** Git can't combine them on its
  own. The push stops, the popup says so, and **your backup stays saved on
  the laptop**. Ask a mentor to fix the conflict (see
  [When a push fails](docs/github.md#when-a-push-fails)). Backing up often
  makes this rare.
* **Push by hand anytime** once you're on internet Wi-Fi: `git pull` then
  `git push` in the robot code folder sends every backup that hasn't gone up
  yet.

[More about GitHub for teams](docs/github.md): reading history on GitHub,
seeing what changed between two backups, and adding a second laptop.

### Optional: let the helper switch Wi-Fi for you

If you tick **Switch Wi-Fi automatically** under More options and fill in both
Wi-Fi names, the helper hops to internet Wi-Fi to push (or to get teammates'
backups), then comes back:

```mermaid
flowchart LR
    A["📶 Hub Wi-Fi<br/>copy code off the Hub"] --> B["💾 Save a backup<br/>(no network needed)"]
    B --> C["🌐 Internet Wi-Fi<br/>push to GitHub"]
    C --> D["📶 Back to Hub Wi-Fi"]
```

Join both networks once by hand first, so the laptop remembers their
passwords. Wi-Fi switching is off by default.

---

## 🛠 One-time setup

* **A mentor does Step 1 once per laptop** (about 10 minutes).
* **Each student does Steps 2 to 6 once**, logged in to the laptop with their
  own laptop account (about 10 minutes). That way every backup is labeled with
  the right person's name, and everyone's GitHub sign-in stays their own.

The [setup video](https://github.com/user-attachments/assets/952b8cfc-c8de-4bbe-8203-848c4d007f91) shows every step on a Mac. Its last step looks like
this:

<img src="docs/videos/preview-setup.gif" alt="Clip from the setup video: clicking the extension's icon on the Hub's page, pasting the token, the light turning green with Connected to robot, and ticking Push to GitHub" width="100%">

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
winget install GitHub.cli
```

Close PowerShell and open a new one so it finds the new programs. On Windows,
type `py` wherever this README says `python3`.

</details>

<details>
<summary><b>🍎 macOS</b></summary>

Install [Homebrew](https://brew.sh) if you don't have it, then in
**Terminal**:

```bash
brew install python git gh
brew install --cask android-platform-tools
```

</details>

<details>
<summary><b>🎩 Fedora Linux</b></summary>

```bash
sudo dnf install python3 git android-tools gh
```

</details>

Check that they work:

```bash
python3 --version     # 3.10 or higher
git --version
adb version
gh --version
```

Last, give each student their own account on the laptop: **Settings →
Accounts → Other users** on Windows, **System Settings → Users & Groups** on
macOS, or **Settings → Users** on Fedora.

> **Chromebook?** Not supported yet. It's on the list for later.

### Step 2: Sign in and get the code

From here on, log in to the laptop **as yourself**. You need a GitHub account
and an invite to your team's robot code repo (see
[Turn it on in 5 steps](#turn-it-on-in-5-steps)). In a terminal:

```bash
gh auth login        # GitHub.com, HTTPS, "Yes" to Git, then log in with a browser
mkdir robotics
cd robotics
git clone https://github.com/abhinavrau/ftc-control-hub-sync.git
git clone https://github.com/YOUR-TEAM/team-12345-robot-code.git
cd ftc-control-hub-sync
python3 scripts/use_my_github_name.py
git config --global pull.rebase true
```

* `gh auth login` lets the helper push to GitHub as you, without asking for a
  password.
* The two `git clone` lines download this tool and your team's robot code
  repo into the `robotics` folder. Use your own team's address for the second
  one (the green **Code** button on the repo's GitHub page).
* `use_my_github_name.py` copies the name on your GitHub profile into Git, so
  your backups say **by** you. It uses GitHub's private no-reply email, so
  your real email is never in the history.
* `pull.rebase true` makes `git pull` simple when you pull by hand.

<details>
<summary>Not using GitHub at all?</summary>

Skip `gh auth login` and the robot code clone. In the `robotics` folder, make
an empty local repo instead, and tell Git your name yourself:

```bash
git init team-12345-robot-code
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

</details>

### Step 3: Start the helper

In the `ftc-control-hub-sync` folder, run:

```bash
python3 scripts/local_helper.py      # macOS / Fedora
py scripts/local_helper.py           # Windows
```

Leave this window open while you work. There's no config file to write: the
first time, the helper says **Not set up yet** and waits for the extension.

### Step 4: Add the browser extension

<details open>
<summary><b>Chrome or Edge</b></summary>

1. Go to `chrome://extensions` (or `edge://extensions`).
2. Turn on **Developer mode** (top right).
3. Click **Load unpacked** and pick the `extension` folder.
4. Click the puzzle-piece icon and **pin** Salsanator.

</details>

<details>
<summary><b>Firefox (140 or newer)</b></summary>

1. Go to `about:debugging#/runtime/this-firefox`.
2. Click **Load Temporary Add-on** and pick `extension/manifest.json`.

⚠️ Firefox removes temporary add-ons when it restarts, so you'll need to load
it again each time. A permanent install needs the extension to be signed by
Mozilla, which hasn't been done yet.

</details>

### Step 5: Finish setup in the browser

Click Salsanator's icon. The first time, a **Set up Salsanator** page opens
and asks three things:

1. **Where is your team's robot code?** Pick the robot code repo from Step 2
   (the helper lists the Git repos it finds on this laptop, robot-looking ones
   first), type another folder, or paste the repo's GitHub link to download it.
   It also checks that Git and adb are installed and that Git knows your name.
2. **Which Wi-Fi networks do you use?** If you're on the robot's Wi-Fi right
   now, it's filled in for you.
3. **Send backups to GitHub?**

<p align="center">
  <img src="docs/images/setup-page.png" alt="The Set up Salsanator page: the team's robot code repo found and picked, the robot Wi-Fi filled in from the network the laptop is on, and Send backups to GitHub ticked" width="480">
</p>

Click **Finish setup**. The helper saves `config.local.json` and makes the
secret token itself, and the extension keeps it, so there's nothing to copy or
paste. To change the robot code folder later, open **More options** and click
**Change robot code folder or redo setup**.

🎉 You're set up. Now [back up in 4 steps](#-back-up-in-4-steps).

---

## ⚙️ Advanced and More options

Two folded sections hold the settings you rarely need. Click one to open it. There's no Save button: every change saves by itself, and a green
**✓ Saved** shows under the Wi-Fi boxes when it does.

### Advanced (on the Get old code back tab)

<p align="center">
  <img src="docs/images/popup-advanced.png" alt="The Advanced section: a Keep original names checkbox and a Name prefix for the copy box set to the backup's date and time" width="340">
</p>

| Setting | What it does |
| --- | --- |
| **Keep original names** | Puts the programs back with their real names, like `MecanumTeleOp`. Only for a new or wiped Hub: if a program with that name is already there, nothing is restored. |
| **Name prefix for the copy** | The start of the restored copy's name. It's the backup's date and time unless you change it, so `Dec19_1131pm` gives `Dec19_1131pm_MecanumTeleOp`. It must start with a letter and use only letters, digits and `_`. Change it if a copy with that name is already on the Hub. |

### More options (at the bottom of both tabs)

<p align="center">
  <img src="docs/images/popup-more-options.png" alt="More options: the helper token box with a Show button, Push to GitHub after each backup and Switch Wi-Fi automatically ticked, the Hub and internet Wi-Fi names, Helper Online and Hub Reachable badges, an Open Hub web page link and the activity log" width="340">
</p>

| Setting | What it does |
| --- | --- |
| **Change robot code folder or redo setup** | Opens the setup page again ([Step 5](#step-5-finish-setup-in-the-browser)). |
| **Helper token** | The password the popup uses to talk to the helper. Setup fills it in; you only type it if you wrote `config.local.json` by hand. **Show** lets you check it. |
| **Push to GitHub after each backup** | Also sends every backup to your team's GitHub, so the heat level can reach Ghost Pepper ([how](#-back-up-to-github-and-work-as-a-team)). |
| **Switch Wi-Fi automatically** | Lets the helper join the Hub's Wi-Fi to back up and the internet Wi-Fi to push, then switch back. Fill in **Robot Wi-Fi** (the Hub's network, like `FTC-12345-RC`) and **Internet Wi-Fi** (your school or home network) ([more](#optional-let-the-helper-switch-wi-fi-for-you)). |
| **Helper / Hub badges** | Whether the helper is running on this laptop and whether it can reach the Hub. |
| **Open Hub web page** | Opens the Hub's Blocks and OnBot Java page in a new tab. |
| **Activity log** | Everything the popup did, newest first. Copy it for a mentor when something goes wrong. |

## 🧯 Troubleshooting

| You see | Try this |
| --- | --- |
| **Helper not running** | The helper window isn't running. Start it: `python3 scripts/local_helper.py` (Setup Step 3). |
| **Let's get you set up** | Click **Start setup** and answer the three questions (Setup Step 5). |
| **Pair this browser** | The helper was set up with a different copy of the extension (another browser, or the `extension` folder moved). Stop the helper, start it again with `python3 scripts/local_helper.py --pair`, then click **Start setup**. |
| **Wrong helper token** | The token under **More options** doesn't match `helper_token` in `config.local.json`. Click **Change robot code folder or redo setup**, or copy it again. |
| **Robot not connected** | Join the Hub's Wi-Fi, and make sure the Hub is powered on. |
| **reports it as not ready** or **device offline** | The laptop's link to the Hub went stale (the Wi-Fi dropped or the Hub restarted). Turn the Hub off and on, rejoin its Wi-Fi, and sync again. |
| **Already backed up. Nothing changed since last time.** | Nothing changed since your last backup, so there's nothing new to save. That's fine. |
| **Please tell me who you are** | Git doesn't know who you are yet. Run `python3 scripts/use_my_github_name.py` (Setup Step 2). |
| The backup list says **by** the wrong person | Backups are labeled with whoever is logged in to the laptop. Log in as yourself, and run `python3 scripts/use_my_github_name.py` once (Setup Step 2). |
| **Push to GitHub failed** | Your code is still saved on the laptop. Usually you're on the Hub's Wi-Fi, which has no internet. Get on internet Wi-Fi and run `git push` in the robot code folder. |
| Push failed: **a teammate pushed a backup that changes the same lines** | Two laptops changed the same code. Your backup is safe on the laptop. A mentor runs `git pull --rebase` in the robot code folder, fixes the conflict, then `git push` ([how](docs/github.md#when-a-push-fails)). |
| Push failed with **Authentication failed** or **could not read Username** | This laptop isn't signed in to GitHub. Run `gh auth login` once. |
| **Couldn't get teammates' backups: No internet** | The laptop is on the Hub's Wi-Fi. Join internet Wi-Fi and click **Get teammates' backups** again, or tick **Switch Wi-Fi automatically** under More options. |
| **Couldn't get teammates' backups** and **changes the same lines** | Your own unpushed backup and a teammate's changed the same code. Nothing changed on the laptop. Ask a mentor ([how](docs/github.md#when-a-push-fails)). |
| **Names already exist on the Hub** | A restore with that prefix was already done. Change the prefix under **Advanced**. |
| **● Not saved** in the Blocks editor | Click the editor's **Save OpMode** button. A backup saves what's saved on the Hub. |
| **Backing up: all Java** but you changed Blocks | Open your Blocks program in the Hub's Blocks editor, then reopen the popup. |
| **Not found on the Hub** | The program was renamed or deleted, or never saved. Save it in the Blocks editor and sync again. |
| **Busy** | Another sync or restore is still running. Wait for it to finish. |
| The popup closed during a sync | That's normal when you click the Hub page. Reopen the popup and it shows the result. |

Still stuck? The helper's terminal window prints the real `adb` or `git`
error. Show it to a mentor.

---

## 🔍 How it works (for the curious)

You don't need this part to use the tool. Read it if you want to know what's
going on under the hood.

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

<details>
<summary><b>What happens when you click Back Up, step by step</b></summary>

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
        Helper->>GH: Get teammates' backups (git fetch + rebase)
        Helper->>GH: git push
    end
    Helper-->>Ext: Done
    Ext-->>You: ✅ Backed up at 7:43 PM
```

If copying from the Hub fails partway, **nothing is committed**, so a
half-copied mess never ends up in your history.

Each Blocks program is two files: `LogGamepad.blk` (your blocks) and
`LogGamepad.js` (made by the editor when you save; it's what the robot runs).
Both are backed up and restored together.

</details>

<details>
<summary><b>What happens when you Restore, step by step</b></summary>

```mermaid
flowchart TD
    A["Click the 'Get old code back' tab"] --> B["Pick a backup by date<br/>(last 15 backups)"]
    B --> C["Tick the programs you want back<br/>(the open one is ticked for you)"]
    C --> D["Click 'Restore as a copy'<br/>new name starts with the backup's date, like Dec16_743pm"]
    D --> E{"Any of those names<br/>already on the Hub?"}
    E -- "Yes" --> F["❌ Stop. Nothing is copied.<br/>Change the prefix under Advanced."]
    E -- "No" --> G["✅ Copy files to the Hub<br/>with the new names"]
    G --> H["Java class names and OpMode names<br/>get the prefix too, so it still builds"]
```

</details>

### Restoring a Java file

Restoring `AutoBlue.java` from the backup made Dec 16 at 7:43 PM gives you:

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

## 🛡 What this tool never does

* ❌ Overwrite a program on the Hub. Restores use a new name, and even with
  **Keep original names** nothing is copied if a name is already there.
* ❌ Commit a half-copied backup. If any copy fails, nothing is committed.
* ❌ Touch other files in your robot repo. It only commits your programs in
  `blocks/` and `java/src/`.
* ❌ Save or change your blocks. It only reads whether they're saved.
* ❌ Listen to other computers. The helper only accepts connections from your
  own laptop, and it only does anything when the extension sends the right token.

## 📖 Words you'll see

| Word | Meaning |
| --- | --- |
| **Control Hub** | The robot's brain. It stores and runs your OpModes. |
| **OpMode** | One program you can pick on the Driver Station, like an autonomous or a TeleOp. |
| **Blocks / OnBot Java** | The two editors built into the Hub's web page. |
| **adb** | Android Debug Bridge. The Hub runs Android, and adb copies files to and from it. |
| **Git** | A program that remembers every saved version of your files. |
| **Repo** | A Git repository: a folder that remembers every saved version of its files. |
| **Commit** | One saved snapshot in Git, with a note. Every backup is one commit. |
| **GitHub** | A website that stores Git repos online so your team can share them. |
| **Push** | Upload your commits to GitHub so the whole team has them. |
| **Pull** | Download your teammates' commits from GitHub to your laptop. |
| **Terminal** | The text window where you type commands (PowerShell on Windows, Terminal on macOS and Fedora). |

---

## For mentors and developers

```
ftc-control-hub-sync/
├── scripts/
│   ├── local_helper.py     the helper (Python 3.10+, standard library only)
│   ├── use_my_github_name.py  labels a student's backups with their GitHub name
│   ├── hub_smoke.py        real-Hub test session
│   └── *_video.py          record the tutorial, setup and real-Hub check videos
├── extension/              Manifest V3 popup for Chrome and Firefox (logo, icons, fonts)
├── tests/                  pytest suite with a fake Hub (no Control Hub needed)
├── docs/                   reference, development notes, GitHub guide, screenshots, videos
├── config.local.example.json
└── backups/                ignored: raw pull per sync, newest 20 kept
```

* [GitHub for teams](docs/github.md): sharing backups, reading history, and
  more than one laptop.
* [Brand](docs/brand.md): the Salsanator logo, colors, fonts, catchphrases
  and heat levels.
* [Reference](docs/reference.md): every config key, the helper's HTTP API,
  and exactly what sync and restore guarantee.
* [Development and testing](docs/development.md): running the tests (no Hub
  needed), running CI by hand, the real-Hub session, and recording the videos.
* [Firefox manual checklist](extension/FIREFOX_CHECKLIST.md).

The helper keeps a raw copy of each pull in `backups/` (newest 20), in this
tool's folder, as a safety net outside Git.
