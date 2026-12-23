<p align="center">
  <img src="docs/diagrams/banner.svg" alt="Salsanator: I'll be back(ed up) The logo is a taco, half tortilla and half chrome robot, wearing dark sunglasses with its red eye glowing through." width="720">
</p>

<p align="center">Back up, restore and share your FTC Block and OnBot Java code. Made by the Taco Terminators.</p>

**Never lose working Block and OnBot Java code again. And it generates awesome docs too!**

* **Back up in one click:** your Blocks and OnBot Java programs, straight from
  the Control Hub.
* **Get any old version back** when something breaks, without touching what's
  on the robot now.
* **Share with your team** on GitHub, so everyone has the latest code.
* **A readable page for every Blocks program**, so mentors, judges and
  teammates can read your code without the robot.

### 💾 Back up in one click

Type what you changed, pick how well it works, click **Back Up**. Your code is
saved on the laptop, and with **Push to GitHub** option checked it goes to your team's
GitHub too.

<img src="docs/videos/preview-backup.gif" alt="Clip: the popup knows MecanumTeleOp is open; typing a note, picking Works on robot, clicking Back Up, the live steps as the laptop hops to the internet Wi-Fi to send it to GitHub and back, and Ghost Pepper: backed up here and on GitHub" width="100%">

<sub>In the [full tutorial](#-walkthroughs) at 0:14.</sub>

### ⚠️ Forgot to save? It tells you

An orange **Not saved** tag shows in the Blocks editor, and the popup warns you
before you back up.

<img src="docs/videos/preview-unsaved.gif" alt="Clip: changing the speed to 0.5 shows an orange Not saved tag, the popup warns that MecanumTeleOp is not saved, and clicking Save OpMode clears it" width="100%">

<sub>In the [full tutorial](#-walkthroughs) at 1:13.</sub>

### ⏪ Get any old version back

Pick a backup by date, and it goes back on the Hub as a **copy**. Your current
program is never touched.

<img src="docs/videos/preview-restore.gif" alt="Clip: picking an older backup by date and who made it, restoring MecanumTeleOp as a copy, and opening the dated copy in the Blocks editor with speed back to 0.8" width="100%">

<sub>In the [full tutorial](#-walkthroughs) at 2:17.</sub>

### 📖 Documentation for your Block code

Every backup of a Block program makes a markdown page with its picture, the
motors it uses, the notes, and links to the Java it calls. With upload to GitHub  [checked](#-share-with-your-team-on-github) you can easily share your code with your teammates, mentors and judges. No robot needed.

<img src="docs/images/blocks-docs-page.png" alt="A program's page on GitHub: Arm Auto, an Autonomous program in the Red side group. It lists the Java methods it calls (RobotParts.init, driveForward, raiseArm, openClaw), each linked to its code with its description, then the notes from the blocks, like 0.8, not 0.5: the arm stalls below 0.6 with a sample, then a picture of the blocks" width="640">

<sub>[How the pages are made](#-read-blocks-code-without-the-robot)</sub>


## 🚀 Quick start

About 20 minutes the first time. After that, a backup takes 10 seconds.

1. **Mentor, once per team:** make a private GitHub repo for your robot code
   and invite each student ([how](#mentor-make-the-robot-code-repo)).
2. **Get this tool (each student, once per laptop):** log in to the laptop
   as yourself and make a `robotics` folder in your home folder. Then either
   click the green **Code** button on this page, **Download ZIP**, and unzip
   it into `robotics`, or, if you have Git, run this in a terminal inside
   `robotics`:

   ```bash
   git clone https://github.com/abhinavrau/ftc-control-hub-sync.git
   ```

   ([details](#step-1-get-this-tool))
3. **Run the setup:** in the tool's folder, double-click `setup-windows.cmd`
   (Windows) or run `bash setup.sh` in a terminal (macOS, Fedora). Say yes
   when it asks to install things ([details](#step-2-run-the-setup)).
4. **Add the extension:** in Chrome go to `chrome://extensions`, turn on
   **Developer mode**, click **Load unpacked**, pick the `extension` folder,
   and pin Salsanator. Click its icon and answer the 3 setup questions
   ([Edge and Firefox](#step-3-add-the-extension)).
5. **Back up:** join the robot's Wi-Fi, open your program in the Blocks
   editor, click **Save OpMode**, then click Salsanator, write a note and
   click **Back Up**. A green **Backed up** box means it worked. 🎉
   ([more](#-back-up-every-practice))
6. **Something broke?** Open the **Get old code back** tab, pick a backup,
   and click **Restore as a copy**. Your current program is never touched
   ([more](#-get-old-code-back)).

Stuck? See [Troubleshooting](#-troubleshooting). New to words like *repo*,
*commit* and *push*? See [Words you'll see](#-words-youll-see).

## 📺 Walkthroughs 

**▶️ How to use it** · 4½ min · for students




https://github.com/user-attachments/assets/c108a7d6-047d-4e85-be0e-73eefe673206




0:14 Your first backup · 1:13 Change something (and forget to save) ·
2:17 Get an old version back · 3:03 OnBot Java · 3:42 Tips for power users

**▶️ Set it up** · 3 min · once per laptop and student (shown on a Mac)






https://github.com/user-attachments/assets/7d33f31d-7526-4838-a5e4-aca9a4816cd7




0:06 Get this tool · 0:16 Run the setup · 1:12 Add the extension and answer its
setup page

<!-- Maintainers: the players above are the user-attachments links GitHub made
     when docs/videos/tutorial.mp4 and setup.mp4 were dragged into the README
     editor on github.com. After re-recording, drag the new files in the same
     way and replace both links (and the setup video link in One-time setup).
     The clips are GIFs from scripts/make_readme_clips.py: they show one
     feature each, since the player always starts a video at 0:00. -->

---

## 🛠 One-time setup

One command does almost all of it. It checks for the tools it needs and asks
before installing anything. Watch it on a Mac in the
[setup video](https://github.com/user-attachments/assets/7d33f31d-7526-4838-a5e4-aca9a4816cd7) (3 minutes).

| Who | When | What |
| --- | --- | --- |
| A mentor | Once per team | [Make the robot code repo](#mentor-make-the-robot-code-repo) and invite everyone, and give each student their own account on each laptop. |
| Each student | Once per laptop | Log in to the laptop **as yourself** and do [Steps 1 to 3](#step-1-get-this-tool) (about 10 minutes, mostly waiting). Your backups get your GitHub username, and your GitHub sign-in stays yours. |

> **Chromebook?** Not supported yet. It's on the list for later.

### Mentor: make the robot code repo

If your team won't use GitHub, skip steps 1 and 2: setup offers a
**local** robot code repo instead.

1. **Make the repo.** On GitHub click **New repository**, name it
   something like `team-12345-robot-code`, pick **Private**, and tick **Add a
   README file**. This is a different repo from this tool. A free
   [GitHub Organization](https://docs.github.com/en/organizations) for the
   team is a good home for it.
2. **Invite your team.** In the repo, go to **Settings → Collaborators** (or
   add students to the organization) and add each student's GitHub username.
   Each student needs their own account at [github.com](https://github.com)
   and accepts the invite. GitHub accounts are for ages 13 and up; a younger
   student backs up while a mentor is signed in, and those backups show the
   mentor's name.
3. **Give each student a laptop account.** **Settings → Accounts → Other
   users** on Windows, **System Settings → Users & Groups** on macOS, or
   **Settings → Users** on Fedora.

### Step 1: Get this tool

Make a `robotics` folder in your home folder and put this tool in it.

* **Already have Git?** In a terminal:

  ```bash
  mkdir robotics
  cd robotics
  git clone https://github.com/abhinavrau/ftc-control-hub-sync.git
  ```

* **No Git yet?** On this repo's GitHub page, click the green **Code** button,
  then **Download ZIP**, and unzip it. Setup installs Git and then makes a
  proper copy in `robotics/ftc-control-hub-sync` for you, because the
  extension loads from there and updates with `git pull`.

### Step 2: Run the setup

| Laptop | Do this |
| --- | --- |
| 🪟 Windows | Double-click **`setup-windows.cmd`** in the tool's folder. If Windows says it protected your PC, click **More info**, then **Run anyway**. |
| 🍎 macOS | Open **Terminal** in the tool's folder and run `bash setup.sh` |
| 🎩 Fedora | Open a terminal in the tool's folder and run `bash setup.sh` |

Answer its questions. It goes like this:

1. **Checks for Python 3.10+, Git, adb and GitHub's `gh` tool.** If any are
   missing, it lists them and the exact install command, and asks first. It
   installs with winget on Windows, Homebrew on macOS (it asks before
   installing Homebrew too), and dnf on Fedora. Your computer may ask for an
   admin password.
2. **Signs you in to GitHub.** Your browser opens; log in there. It then
   labels your backups with your GitHub username and GitHub's private
   no-reply email, so your real name and email stay out of the history. If
   Git already has a name and email on this laptop, it shows them and keeps
   them unless you choose to switch. Also turn on **Keep my email addresses
   private** in [GitHub's email settings](https://github.com/settings/emails),
   so edits you make on the GitHub website stay private too.
3. **Asks which repo holds your team's robot code**, from a list of the repos
   you can reach, and downloads it next to this tool. Pick **local** if your
   team doesn't use GitHub.
4. **Writes `config.local.json`** with your robot code folder. Nobody has to edit it.
5. **Asks to start the helper now and every time you log in**, so you never
   see **Helper not running**. Say no if you'd rather start it yourself.
6. **Shows the folder for the extension**, for Step 3.

Run it again any time. It keeps what's already set up and fixes what isn't.

### Step 3: Add the extension

The last part has to be done by hand, because browsers don't let a script add
an extension.

<details open>
<summary><b>Chrome or Edge</b></summary>

1. Go to `chrome://extensions` (or `edge://extensions`).
2. Turn on **Developer mode** (top right).
3. Click **Load unpacked** and pick the `extension` folder inside
   `robotics/ftc-control-hub-sync` (setup printed the full path).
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

Then click Salsanator's icon. The first time, a **Set up Salsanator** page
opens and asks three things:

1. **Where is your team's robot code?** The folder setup picked is already
   chosen. The page also lists other Git repos it finds on this laptop,
   robot-looking ones first, and lets you type a folder or paste a GitHub link
   to download one. It checks that Git and adb are installed and that Git
   knows your name.
2. **Which Wi-Fi networks do you use?** If you're on the robot's Wi-Fi right
   now, it's filled in for you.
3. **Send backups to GitHub?**

<p align="center">
  <img src="docs/images/setup-page.png" alt="The Set up Salsanator page: the team's robot code repo found and picked, the robot Wi-Fi filled in from the network the laptop is on, and Send backups to GitHub ticked" width="480">
</p>

Click **Finish setup**. The helper makes the secret token and the extension
keeps it, so there's nothing to copy or paste. To change the robot code folder
later, open **More options** and click **Change robot code folder or redo
setup**.

🎉 You're set up. Now [back up](#-back-up-every-practice).

**Rather do it by hand?** Every step setup does is written out in
[Manual setup](docs/manual-setup.md).

---

## 💾 Back up every practice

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
  <img src="docs/images/popup-synced.png" alt="The popup after a backup: both status lines say backed up, the heat level is Hot (two peppers), and a green box says Backed up at 9:32 PM: MecanumTeleOp + all Java" width="340">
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
* **Every Blocks program at once:** under **More options**, **Back up all
  Blocks programs** saves every program on the Hub, teammates' unfinished ones
  too, after you confirm. Use it at the start of a season or before a
  competition, so every program has a page.
* **Pages:** every backup also updates `blocks-docs/` (a page for each
  Blocks program that has been backed up, with its picture in
  `blocks-docs/pictures/`) and `robot-config/` (your robot configurations). See
  [Read Blocks code without the robot](#-read-blocks-code-without-the-robot).
* **Where:** each robot's code has its own folder in your robot repo,
  `robots/<robot name>/`, named after its Control Hub to start (like
  `robots/17346-RC/`). Teams with more than one robot: see
  [More than one robot](#-more-than-one-robot).

The popup shows what it will save and whether it changed since last time:

```text
Backing up: LogGamepad + all Java
✓ LogGamepad: backed up Tue, Dec 16, 7:43 PM
● All Java: changed since the backup on Tue, Dec 16, 7:43 PM
```

### 🤖 More than one robot

Each robot's code lives in its own folder, `robots/<robot name>/`, so two
robots never mix their programs, Java or pages. Salsanator tells Hubs apart by
their serial number, which never changes, and keeps the list in `robots.json`
in your robot repo, so every laptop on the team agrees.

* **The first Hub** you back up becomes a robot named after the Hub (its Wi-Fi
  name, like `17346-RC`). Nothing to answer.
* **Another Hub** shows a **New Control Hub** card in the popup before you can
  back it up. Pick **Add robot** for a new robot and give it a name, or
  **Same robot, new Hub** if it replaced a broken Hub, so the robot keeps its
  history.
* **Rename a robot** under **More options** → **Robot name**. Its folder moves
  in one backup, and its older backups stay in its list. A new name must differ
  by more than capital letters, because Windows and Mac folders can't tell
  `Dumbo` from `dumbo`.
* **Two laptops** that each added a robot before getting the other's changes
  are fine: Salsanator combines both robot lists when it gets teammates'
  changes.
* **Get old code back** lists only the backups of the robot you're connected
  to, and won't put one robot's code on another robot's Hub.

### 🖼️ Read Blocks code without the robot

Every backup also makes a page for each Blocks program, so a mentor, a judge
or a teammate at home can read your code on GitHub with no Control Hub.
Open your robot's **`blocks-docs`** folder in your robot code repo on GitHub
(`robots/<robot name>/blocks-docs`): it lists
every program, and each program has its own page with its picture, the motors
and sensors it uses, its functions, the notes you wrote in the blocks, and
links to the exact lines of any Java methods it calls (the **call Java method**
blocks). A page warns if the program uses a device the active configuration
doesn't have. The robot's **`robot-config`** folder lists its robot configurations:
every motor, servo and sensor name, and which port it's plugged into.

**The pages are made from your own files by fixed rules. Nothing is written
by AI**, and the notes are exactly what you typed in your blocks. So the
better your notes, the better the page: see the tips below.

The pictures are drawn on your laptop by the Hub's own Blocks editor, in
Chrome, Edge or Firefox (it runs hidden; you won't see a window). Only programs
that changed are drawn again. If a picture can't be drawn, your backup is still
saved, and it tries again next time. More in
[How the Blocks pages are made](#how-the-blocks-pages-are-made).

Don't want the pages? Set `"blocks_pictures": false` in the helper's settings
file. Pictures are saved as SVG, which keeps your repo small; see
[`picture_format`](docs/reference.md#picture-formats) for other choices.

<details>
<summary><b>Make your Blocks code easy for others to read</b></summary>

Each program's page shows the notes you write in your blocks, so a few good notes go a
long way:

* **Comment blocks as headings.** Drag a comment block (in
  **Miscellaneous**) above each part of your program, like `Drive with the
  left stick` or `Raise the arm to the top`. The FTC sample programs do this.
* **Notes on one block.** Right-click a block and pick **Add Comment** to
  explain something tricky, like why a motor is reversed. It shows as a blue
  **?** in the editor and as a note on the program's page.
* **Functions with clear names.** Put repeated steps in a function
  (**Functions** menu) called something like `raiseArm`, so the main loop
  reads like a list of steps.
* **Clear names.** Name variables and devices for what they are:
  `armPower`, not `x`; `left_drive`, not `motor0`.
* **Group your OpModes.** Set **Group** in the editor (like `Red side`) so the
  Driver Station list and the list of programs stay tidy.
* **Writing Java for your Blocks?** The `comment` in `@ExportToBlocks(comment =
  "...")` is shown next to the method on every page that calls it, with a link
  to its code. The list of programs also shows which programs use each Java
  class, so you know what to test after changing it.

</details>

## ⏪ Get old code back

Restoring **never overwrites** anything on the Hub. It puts the old version
on the Hub as a **copy**, with the backup's date in front of its name, so you
can test the old one next to the new one.

1. In the popup, click the **Get old code back** tab. Want a backup a teammate
   made on another laptop? Click **Get latest changes from GitHub** first (see
   [working as a team](#rules-for-working-as-a-team)).
2. Pick a backup by its date, who made it, and its note (the last 15 are
   listed), like `Sat, Dec 19, 10:34 AM by maya-codes - MecanumTeleOp: Slowed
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

---

## 🤝 Share with your team on GitHub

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

### Turn it on

You need the team's robot code repo on GitHub and the
[one-time setup](#-one-time-setup) done as yourself. Setup signs you in to
GitHub, so the helper can push without asking for a password, and labels every
backup you make with your GitHub name.

Then, in the popup, open **More options** and tick **Push to GitHub after each
backup** (it's already ticked if you said yes on the setup page). Next backup,
the green box says it was pushed. Open your repo on GitHub and click
**Commits** to see it.

> **The Hub's Wi-Fi has no internet.** Pushing needs internet, so a push made
> while you're on the Hub's Wi-Fi fails, but **your backup is still saved on
> the laptop**. Push later from a terminal (see below), or let the helper
> [switch Wi-Fi for you](#optional-let-the-helper-switch-wi-fi-for-you).

### Rules for working as a team

* **One Hub, many laptops is fine.** The Hub is the real copy of your code.
  Each laptop just saves snapshots of it.
* **Get the latest changes before you restore.** The restore list only shows
  backups this laptop knows about. Click **Get latest changes from GitHub** on the
  **Get old code back** tab to download the ones your teammates pushed from other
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
Wi-Fi names, the helper hops to internet Wi-Fi to push (or to get the latest changes from
GitHub), then comes back:

<p align="center">
  <img src="docs/diagrams/wifi-switch.svg" alt="Switch Wi-Fi automatically, in 4 steps: 1 on robot Wi-Fi, copy code off the Hub. 2 Save the backup, no network needed. 3 On internet Wi-Fi, push to GitHub. 4 Back to robot Wi-Fi, ready for the next backup." width="100%">
</p>

While it's away, the popup shows each step as it happens, and says the robot is
disconnected for a moment, which is normal. It takes about half a minute. The
first time, it also explains why the Wi-Fi switches.

<p align="center">
  <img src="docs/images/popup-wifi-steps.png" alt="The popup while getting the latest changes: Switching to Internet Wi-Fi is running, Getting changes from GitHub and Going back to Robot Wi-Fi are next, with a note that the robot is disconnected for a moment and the first-time note on why the Wi-Fi switches" width="340">
</p>

Join both networks once by hand first, so the laptop remembers their
passwords. On a Mac, also type both Wi-Fi passwords on the setup page (More options,
then **Change robot code folder or redo setup**): macOS joins a network from the
helper only when it's given the password. They stay in the helper's settings file
on the laptop. Wi-Fi switching is off by default. With it off, **Get latest changes
from GitHub** first reminds you that the laptop needs internet.

---

## 🧯 Troubleshooting

Find the message you see in the popup. Settings named here are explained in
[Settings](docs/settings.md).

### Setup and the helper

| You see | Try this |
| --- | --- |
| **Helper not running** | Run the [setup](#step-2-run-the-setup) again and say yes to starting the helper at login, or start it yourself: double-click **start-helper.cmd** (Windows) or **start-helper.command** (macOS) in the tool's folder, or run `bash start-helper.sh` (Fedora). |
| **Let's get you set up** | Click **Start setup** and answer the three questions ([setup Step 3](#step-3-add-the-extension)). |
| **Pair this browser** | The helper was set up with a different copy of the extension (another browser, or the `extension` folder moved). Click **Start setup**: the page shows the command that pairs this one. |
| **Wrong helper token** | The token under **More options** doesn't match `helper_token` in `config.local.json`. Click **Change robot code folder or redo setup** there. |
| **Please tell me who you are** | Git doesn't know who you are yet. Run the [setup](#step-2-run-the-setup) again. |

### Backing up

| You see | Try this |
| --- | --- |
| **Robot not connected** | Join the Hub's Wi-Fi, and make sure the Hub is powered on. |
| **Connected to** the wrong robot | The laptop joined another robot's Hub Wi-Fi (this happens when Hubs are switched on and off). Join the right Hub's Wi-Fi; the light at the top changes within a few seconds. If you clicked Back Up just as it switched, nothing was backed up: check your note and click again. |
| **New Control Hub** | Salsanator hasn't backed up this Hub before. Pick **Add robot** or **Same robot, new Hub** ([More than one robot](#-more-than-one-robot)). |
| **Robot stuck: restart the Hub** or **The Control Hub's connection is stuck** | The Hub answers on Wi-Fi, but its adb link is stuck, which can happen after the laptop's Wi-Fi switches away and back. The helper has already tried reconnecting and restarting adb on the laptop. Turn the Hub off and on, wait until its light is green, rejoin its Wi-Fi if the laptop left it, and back up again. Your code on the Hub is safe, and your note is kept. |
| **Already backed up. Nothing changed since last time.** | Nothing changed since your last backup, so there's nothing new to save. That's fine. |
| The backup list says **by** the wrong person | Backups are labeled with whoever is logged in to the laptop. Log in as yourself and run the [setup](#step-2-run-the-setup) once. |
| **● Not saved** in the Blocks editor | Click the editor's **Save OpMode** button. A backup saves what's saved on the Hub. |
| **Backing up: all Java** but you changed Blocks | Open your Blocks program in the Hub's Blocks editor, then reopen the popup. |
| **Not found on the Hub** | The program was renamed or deleted, or never saved. Save it in the Blocks editor and back up again. |
| **Busy** | Another sync or restore is still running. Wait for it to finish. |
| The popup closed during a sync | That's normal when you click the Hub page. Reopen the popup and it shows the result. |

### GitHub and Wi-Fi

| You see | Try this |
| --- | --- |
| **Push to GitHub failed** | Your code is still saved on the laptop. Usually you're on the Hub's Wi-Fi, which has no internet. Get on internet Wi-Fi and run `git push` in the robot code folder. |
| Push failed: **a teammate pushed a backup that changes the same lines** | Two laptops changed the same code. Your backup is safe on the laptop. A mentor runs `git pull --rebase` in the robot code folder, fixes the conflict, then `git push` ([how](docs/github.md#when-a-push-fails)). |
| Push failed with **Authentication failed** or **could not read Username** | This laptop account isn't signed in to GitHub. Run the [setup](#step-2-run-the-setup) again, or `gh auth login`. |
| **Couldn't get the latest changes: No internet** | The laptop is on the Hub's Wi-Fi. Join internet Wi-Fi and click **Get latest changes from GitHub** again, or tick **Switch Wi-Fi automatically** under More options. |
| **Couldn't get the latest changes** and **changes the same lines** | Your own unpushed backup and a teammate's changed the same code. Nothing changed on the laptop. Ask a mentor ([how](docs/github.md#when-a-push-fails)). |

### Getting old code back

| You see | Try this |
| --- | --- |
| **Names already exist on the Hub** | A restore with that prefix was already done. Change the prefix under **Advanced**. |

### Still stuck?

The helper prints the real `adb` or `git` error. Show it to a
mentor. If you started it with a start-helper script, it's in that window.
If setup starts the helper at login, look here:

* **Windows:** the helper's own window, titled *FTC Control Hub Sync helper*.
* **macOS:** the file `~/Library/Logs/ftc-control-hub-sync.log`.
* **Fedora:** run `journalctl --user -u ftc-control-hub-sync -f` in a terminal.

---

## 🛡 What this tool never does

* ❌ Overwrite a program on the Hub. Restores use a new name, and even with
  **Keep original names** nothing is copied if a name is already there.
* ❌ Commit a half-copied backup. If any copy fails, nothing is committed.
* ❌ Touch other files in your robot repo. It only commits inside `robots/`
  (each robot's programs in `blocks/` and `java/src/`, the pages it makes in
  `blocks-docs/` and its robot configurations in `robot-config/`), plus
  `robots.json`, which says which Hub is which robot.
* ❌ Save or change your blocks. It only reads whether they're saved.
* ❌ Listen to other computers. The helper only accepts connections from your
  own laptop, and it only does anything when the extension sends the right token.

---

## 🔍 How it works (for the curious)

You don't need this part to use the tool. Read it if you want to know what's
going on under the hood.

<p align="center">
  <img src="docs/diagrams/where-code-lives.svg" alt="Where your robot code lives. Back Up copies your code from the Control Hub to your laptop over the robot's Wi-Fi (heat level Hot). Push copies it to your team's GitHub over internet Wi-Fi (Ghost Pepper). Get old code back puts it on the Hub as a copy with a new name." width="100%">
</p>

There are three pieces. Two of them run on your laptop.

<p align="center">
  <img src="docs/diagrams/parts.svg" alt="The parts of Salsanator. On your laptop, the browser extension (the popup you click) asks the helper to back up or restore. The helper copies files to and from the Control Hub with adb over the robot's Wi-Fi, saves each backup as a Git commit in the robot code repo, and pushes to team GitHub if that's ticked. The helper only listens to your own laptop and never saves over a program on the Hub." width="100%">
</p>

* **The browser extension** is the button panel. It only talks to the helper on
  your own laptop.
* **The helper** is a small Python program you leave running in a terminal
  window. It does the real work: copies files off the Hub with `adb`, then
  saves them with `git`.
* **The robot code repo** is your team's Git repository for robot code. It's a
  different repo from this one, so your robot's history stays clean.

### What happens when you click Back Up

<p align="center">
  <img src="docs/diagrams/backup-steps.svg" alt="What happens when you click Back Up, in 4 steps. 1: You write what you changed, pick how well it works and click Back Up. 2: The helper copies your open Blocks program and all your Java off the Hub with adb. 3: Git saves it as one commit with your note; if any copy failed, nothing is saved. 4: A green box says Backed up. If Push to GitHub is ticked, the helper gets teammates' changes, then pushes." width="100%">
</p>

<details>
<summary><b>Why two files per Blocks program?</b></summary>

Each Blocks program is two files: `LogGamepad.blk` (your blocks) and
`LogGamepad.js` (made by the editor when you save; it's what the robot runs).
Both are backed up and restored together.

</details>

### How the Blocks pages are made

<p align="center">
  <img src="docs/diagrams/blocks-pages.svg" alt="How the Blocks pages are made, in 3 steps. 1: Your files: your Blocks programs, Java and robot configuration, fresh from this backup. 2: Made on your laptop: fixed rules write the words, and the Hub's own Blocks editor draws the picture in a hidden browser. Only programs that changed are drawn again, and the page links the Java each one calls. 3: On GitHub: one page per program in blocks-docs, pushed with your code, so no robot is needed to read it. No AI: the notes on the page are exactly what you typed in your blocks." width="100%">
</p>

* **The words** come from your files: the program's type and group from its
  settings, devices and functions from its blocks, notes from your comment
  blocks and **Add Comment** notes, and Java descriptions from
  `@ExportToBlocks`. The same files always make the same page.
* **The picture** is drawn by the Blocks editor copied from your own Hub, so it
  matches your SDK version. The helper copies the editor while you're on the
  robot's Wi-Fi, and keeps it on the laptop for later.
* **Nothing leaves your laptop** except your own push to your team's GitHub.

### What happens when you restore

<p align="center">
  <img src="docs/diagrams/restore-steps.svg" alt="Getting old code back in 3 steps. 1: Pick a backup by date, who made it and its note (the last 15 are listed). 2: Tick the programs you want; the open one is already ticked. 3: Click Restore as a copy and confirm. If a program with the new name is already on the Hub, it stops and nothing is copied. Otherwise the copy lands on the Hub with the backup's date in front, like Dec16_743pm_AutoBlue, and Java class and OpMode names get the date too so it still builds." width="100%">
</p>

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
├── setup-windows.cmd       one-command setup for Windows (runs scripts/setup_windows.ps1)
├── setup.sh                one-command setup for macOS and Fedora
├── start-helper.cmd        start the helper on Windows (double-click)
├── start-helper.command    start the helper on macOS (double-click)
├── start-helper.sh         start the helper on Fedora (bash start-helper.sh)
├── scripts/
│   ├── setup.py            the setup steps after the tools are installed
│   ├── local_helper.py     the helper (Python 3.10+, standard library only)
│   ├── use_my_github_name.py  labels a student's backups with their GitHub username
│   ├── hub_smoke.py        real-Hub test session
│   └── *_video.py          record the tutorial, setup and real-Hub check videos
├── extension/              Manifest V3 popup for Chrome and Firefox (logo, icons, fonts)
├── tests/                  pytest suite with a fake Hub (no Control Hub needed)
├── docs/                   reference, development notes, GitHub guide, screenshots, videos
├── config.local.example.json
└── backups/                ignored: raw pull per sync, newest 20 kept
```

* [Manual setup](docs/manual-setup.md): every setup step by hand, if the
  setup script can't run.
* [Settings](docs/settings.md): every option in the popup's Advanced and More
  options sections.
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
