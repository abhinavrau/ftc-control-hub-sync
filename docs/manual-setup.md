# Manual setup

The [one-time setup](../README.md#-one-time-setup) script does all of this for
you. Use this page if the script can't run on your laptop, or if you want to
see exactly what it does.

## 1. Install Python, Git, adb and gh (mentor, once per laptop)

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
type `py` wherever this page says `python3`.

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

## 2. Sign in and get the code

From here on, log in to the laptop **as yourself**. You need a GitHub account
and an invite to your team's robot code repo (see
[Mentor: make the robot code repo](../README.md#mentor-make-the-robot-code-repo)). In a terminal:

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
* `use_my_github_name.py` puts your GitHub username into Git, so your backups
  say **by** you. It uses GitHub's private no-reply email, so your real name
  and email are never in the history. Also turn on **Keep my email addresses
  private** in [GitHub's email settings](https://github.com/settings/emails).
* `pull.rebase true` makes `git pull` simple when you pull by hand.

<details>
<summary>Not using GitHub at all?</summary>

Skip `gh auth login` and the robot code clone. In the `robotics` folder, make
an empty local repo instead, and tell Git a nickname yourself (not your
real name or email, in case the code is shared later):

```bash
git init team-12345-robot-code
git config --global user.name "maya-codes"
git config --global user.email "maya-codes@example.invalid"
```

</details>

## 3. Start the helper

In the `ftc-control-hub-sync` folder, double-click **start-helper.cmd**
(Windows) or **start-helper.command** (macOS). On Fedora, run
`bash start-helper.sh` in a terminal.

Leave its window open while you work. There's no config file to write: the
first time, the helper says **Not set up yet** and waits for the extension.

## 4. Add the extension and finish setup

Add the extension as in [Step 3 of the README](../README.md#step-3-add-the-extension),
then answer the three questions on the **Set up Salsanator** page. Pick the
robot code repo from part 2.
