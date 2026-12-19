# GitHub for teams

The [README](../README.md#-back-up-to-github-and-work-as-a-team) has the 5
steps to turn on **Push to GitHub**. This page is for after that: using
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
| The history of one program | Open its file (like `java/src/.../AutoBlue.java` or `blocks/MecanumTeleOp.blk`) and click **History**. |
| The last backup that worked on the robot | In **Commits**, use your browser's find (Ctrl+F or ⌘F) and search for `tested on bot`. |
| What changed between two backups | Go to `https://github.com/YOUR-TEAM/YOUR-ROBOT-CODE/compare/OLD...NEW`, with the short codes of the two backups (like `a1b2c3d`) in place of `OLD` and `NEW`. |

Java changes are easy to read this way. Blocks files (`.blk`) are XML, so the
changes are harder to read, but you can still see *that* something changed
and when.

## Add another laptop

1. Do the [one-time setup](../README.md#-one-time-setup-per-laptop) on the new
   laptop, including `gh auth login` and the `git config` lines.
2. In Step 2, clone the **same** robot code repo from GitHub. It arrives with
   every backup anyone has pushed.
3. Tick **Push to GitHub after each backup** in the popup on that laptop too.

Now either laptop can restore any backup that was pushed, even one made on the
other laptop. Each push pulls the teammates' backups first, so after a
backup with **Push to GitHub** ticked, the newest backups from every laptop
show up in **Get an old version back**. To get them without backing up, run
`git pull` in the robot code folder.

## Daily habits for a team

* **Start of practice (optional):** on internet Wi-Fi, run `git pull` in the
  robot code folder to see everyone's backups right away. Otherwise the
  helper pulls them at your first push.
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
* `config.local.json` (with your helper token) lives in this tool's folder and
  is never committed or pushed. Don't paste the token into GitHub.
* Students under 13 can't have their own GitHub account. Use the team's
  account or a mentor's for them.
