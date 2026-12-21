#!/usr/bin/env python3
"""Label your backups with your GitHub username and private email.

Run it once, logged in to the laptop as yourself, after `gh auth login`:

    python3 scripts/use_my_github_name.py

It sets Git's user.name to your GitHub username and user.email to your
private GitHub noreply address, so GitHub links each backup to your account
without showing your real name or email. The popup then lists every backup as
"... by <your username>". Also turn on "Keep my email addresses private" at
https://github.com/settings/emails.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True)


def identity_from_profile(profile: dict) -> tuple[str, str]:
    """(name, email) for Git from a GitHub /user response."""
    login = profile["login"]
    return login, f"{profile['id']}+{login}@users.noreply.github.com"


def main() -> int:
    if not shutil.which("gh"):
        print("GitHub's gh tool isn't installed. Install it (see the README, "
              "Setup Step 1), then run this again.")
        return 1
    if not shutil.which("git"):
        print("Git isn't installed. Install it (see the README, Setup Step 1).")
        return 1
    res = run(["gh", "api", "user"])
    if res.returncode != 0:
        print("This laptop account isn't signed in to GitHub yet. Run "
              "'gh auth login' first, then run this again.")
        print(res.stderr.strip())
        return 1
    name, email = identity_from_profile(json.loads(res.stdout))
    for key, value in (("user.name", name), ("user.email", email)):
        res = run(["git", "config", "--global", key, value])
        if res.returncode != 0:
            print(f"Could not set {key}: {res.stderr.strip()}")
            return 1
    print(f"Done. Your backups will say: by {name}")
    print(f"(Git email: {email}, GitHub's private address for you.)")
    print('Also turn on "Keep my email addresses private" at https://github.com/settings/emails')
    return 0


if __name__ == "__main__":
    sys.exit(main())
