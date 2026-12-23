# GitHub for teams

The [README](../README.md#-share-with-your-team-on-github) shows how to turn
on **Push to GitHub**. This page is for after that: using
GitHub to see your history, setting up more laptops, and keeping track of the
code you took to a competition.

## How the pieces fit

```mermaid
flowchart LR
    hub["🤖 Control Hub<br/>(the code the robot runs)"]
    subgraph a["💻 Laptop 1"]
        ra[("📁 robot code repo")]
    end
    subgraph b["💻 Laptop 2"]
        rb[("📁 robot code repo")]
    end
    gh["☁️ GitHub<br/>team-12345-robot-code"]

    hub -- "Back Up" --> ra
    hub -- "Back Up" --> rb
    ra -- "push" --> gh
    gh -- "pull" --> ra
    rb -- "push" --> gh
    gh -- "pull" --> rb
```

* The **Hub** always has the code the robot runs.
* Each **laptop** has its own copy of the robot code repo. A backup saves a
  snapshot there first.
* **GitHub** is the shared copy. Push sends your snapshots up; pull brings
  your teammates' snapshots down.

## See your history on GitHub

Open your robot code repo on github.com.

| I want to see... | Where to click |
| --- | --- |
| Every backup, newest first | **Commits** (the clock icon above the file list). Each line is one backup: `MecanumTeleOp: Slowed arm near the top - tested on bot`. |
| What changed in one backup | Click that backup in **Commits**. Removed lines are red, added lines are green. |
| The history of one program | Open its file (like `robots/17346-RC/java/src/.../AutoBlue.java` or `robots/17346-RC/blocks/MecanumTeleOp.blk`) and click **History**. |
| One robot's backups | Open its folder in `robots/` and click **History**. With more than one robot, each backup's line starts with the robot's name. |
| Who made a backup | Each line in **Commits** shows the student's GitHub username and picture, because each student signs in as themselves. |
| Everything one student backed up | In **Commits**, open the **All users** menu and pick their name. |
| The last backup that worked on the robot | In **Commits**, use your browser's find (Ctrl+F or ⌘F) and search for `tested on bot`. |
| What changed between two backups | Go to `https://github.com/YOUR-TEAM/YOUR-ROBOT-CODE/compare/OLD...NEW`, with the short codes of the two backups (like `a1b2c3d`) in place of `OLD` and `NEW`. |

Java changes are easy to read this way. Blocks files (`.blk`) are XML, so the
changes are harder to read, but you can still see *that* something changed
and when.

## Add another laptop or another student

1. A mentor makes a laptop account for each student on the new laptop.
2. Each student, logged in as themselves, does the
   [one-time setup](../README.md#-one-time-setup). When it asks for the robot
   code repo, they pick the **same** one, which arrives with every backup
   anyone has pushed. Setup also labels their backups with their GitHub username.
3. Each student ticks **Push to GitHub after each backup** in the popup.

Now any laptop can restore any backup that was pushed, even one made on
another laptop. Click **Get latest changes from GitHub** on the **Get old code
back** tab and the newest backups from every laptop show up in the list, each
with **by** and the name of whoever made it. Every push also gets them first.

## Daily habits for a team

* **Start of practice:** on internet Wi-Fi, click **Get latest changes from GitHub**
  in the popup (on the **Get old code back** tab) so you have everyone's
  backups. With **Switch Wi-Fi automatically** ticked, it works from the
  Hub's Wi-Fi too.
* **During practice:** back up from the popup as usual. If you're on the
  Hub's Wi-Fi, pushes fail, and that's fine: the backups wait on the laptop.
* **End of practice:** on internet Wi-Fi, run `git push` in the robot code
  folder (or back up once more with **Push to GitHub** ticked).

## Mark the code you took to a competition

A **tag** is a name stuck on one backup, so you can find it again easily.
After your last backup before a meet, on internet Wi-Fi:

```bash
git tag league-meet-1
git push --tags
```

On GitHub, the tag shows up under **Tags**. In the popup, that backup is still
listed by its date and note.

## When a push fails

| Git says | What happened | Do this in the robot code folder |
| --- | --- | --- |
| `Could not resolve host` | No internet. Usually you're on the Hub's Wi-Fi. | Switch to internet Wi-Fi, then `git push`. |
| "A teammate pushed a backup that changes the same lines" | Two laptops changed the same lines, so Git can't combine them on its own. The helper pulls teammates' backups before every push and stops here instead of guessing. | A mentor runs `git pull --rebase`, fixes the conflicted files, `git add` them, `git rebase --continue`, then `git push`. If unsure, `git rebase --abort` puts everything back. |
| `rejected` or `fetch first` (pushing by hand) | A teammate pushed first. | `git pull --rebase`, then `git push`. |
| `Authentication failed` or `could not read Username` | This laptop isn't signed in to GitHub. | `gh auth login`, then `git push`. |
| `Permission denied` or `403` | Your GitHub account can't write to the repo. | Ask whoever owns the repo to add you under **Settings → Collaborators**. |

Your backup is **always** saved on the laptop before the push, so a failed
push never loses code.

## Keeping things safe

* Keep the robot code repo **Private** unless your team decides to share it.
* Keep students' real names and emails out of the history. Setup labels each
  backup with the student's GitHub username and GitHub's private no-reply
  email. Each student should also turn on **Keep my email addresses private**
  in [GitHub's email settings](https://github.com/settings/emails). Backups
  made before this change keep the old name and email, so check the
  **Commits** list before making a repo public.
* `config.local.json` (with your helper token) lives in this tool's folder and
  is never committed or pushed. Don't paste the token into GitHub.
* Each student signs in to GitHub with their own account, on their own laptop
  account, so nobody pushes as someone else. Don't share a laptop account or
  a GitHub sign-in: the backups would show the wrong name.
* Students under 13 can't have their own GitHub account. They back up while a
  mentor is signed in, and those backups show the mentor's name.
