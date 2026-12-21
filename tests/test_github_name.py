"""scripts/use_my_github_name.py: Git name and email from the GitHub profile."""
from __future__ import annotations

import json
import subprocess

import use_my_github_name as gn


def test_username_and_noreply_email_not_real_name():
    for name in ("Maya Lee", None, ""):
        assert gn.identity_from_profile({"login": "maya-codes", "id": 42, "name": name}) == (
            "maya-codes", "42+maya-codes@users.noreply.github.com")


def fake(monkeypatch, gh_rc=0):
    calls = []

    def run(cmd):
        calls.append(cmd)
        if cmd[:2] == ["gh", "api"]:
            out = json.dumps({"login": "maya-codes", "id": 42, "name": "Maya Lee"})
            return subprocess.CompletedProcess(cmd, gh_rc, out if gh_rc == 0 else "", "not logged in")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(gn, "run", run)
    monkeypatch.setattr(gn.shutil, "which", lambda name: f"/usr/bin/{name}")
    return calls


def test_sets_global_git_identity(monkeypatch, capsys):
    calls = fake(monkeypatch)
    assert gn.main() == 0
    assert ["git", "config", "--global", "user.name", "maya-codes"] in calls
    assert ["git", "config", "--global", "user.email", "42+maya-codes@users.noreply.github.com"] in calls
    out = capsys.readouterr().out
    assert "by maya-codes" in out and "Maya Lee" not in out
    assert "github.com/settings/emails" in out


def test_not_signed_in_changes_nothing(monkeypatch, capsys):
    calls = fake(monkeypatch, gh_rc=1)
    assert gn.main() == 1
    assert not [c for c in calls if c[0] == "git"]
    assert "gh auth login" in capsys.readouterr().out


def test_missing_gh(monkeypatch, capsys):
    monkeypatch.setattr(gn.shutil, "which", lambda name: None if name == "gh" else "/usr/bin/git")
    assert gn.main() == 1
    assert "isn't installed" in capsys.readouterr().out
