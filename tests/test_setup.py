"""scripts/setup.py: the one-command setup, with GitHub and the OS service tools faked.

Git is real. gh, systemctl and launchctl are fakes that record
their calls; "gh repo clone" clones from local bare repos standing in for GitHub.
"""
from __future__ import annotations

import json
import plistlib
import subprocess
from pathlib import Path

import pytest

import setup as su
from conftest import git

PROFILE = {"login": "maya-codes", "id": 42, "name": "Maya Lee"}


class FakeEnv(su.Env):
    def __init__(self, tmp_path: Path, answers=(), signed_in=True, system="Linux", **kw):
        super().__init__(answers_yes=False, system=system, home=tmp_path / "home",
                         python="/usr/bin/python3", **kw)
        self.home.mkdir(exist_ok=True)
        self.github = tmp_path / "github"  # OWNER/NAME -> github/OWNER/NAME.git
        self.answers = list(answers)
        self.signed_in = signed_in
        self.calls: list[list[str]] = []
        self.output: list[str] = []
        self.input = self._answer
        self.out = self.output.append
        self.gitconfig = tmp_path / "gitconfig"

    def _answer(self, prompt: str) -> str:
        self.output.append(prompt)
        assert self.answers, f"unexpected question: {prompt}"
        return self.answers.pop(0)

    def which(self, name):
        return {"git": "/usr/bin/git", "adb": "/opt/platform-tools/adb", "gh": "/usr/bin/gh"}.get(name)

    def helper_running(self):
        return False

    def run(self, cmd, *, interactive=False, cwd=None, stdin=None):
        self.calls.append(list(cmd))
        name = Path(cmd[0]).name
        if name == "git":
            real = ["git", *cmd[1:]]
            if real[1:3] == ["config", "--global"]:  # keep the test runner's own config clean
                real = ["git", "config", "--file", str(self.gitconfig), *cmd[3:]]
            return subprocess.run(real, cwd=cwd, text=True, capture_output=True)
        if name == "gh":
            return self._gh(cmd[1:])
        return subprocess.CompletedProcess(cmd, 0, "", "")  # systemctl, launchctl, clip, python...

    def _gh(self, args):
        done = lambda out="", rc=0, err="": subprocess.CompletedProcess(args, rc, out, err)  # noqa: E731
        if args[:2] == ["auth", "status"]:
            return done(rc=0 if self.signed_in else 1)
        if args[:2] == ["auth", "login"]:
            self.signed_in = True
            return done()
        if args[:2] == ["auth", "setup-git"]:
            return done()
        if args[:2] == ["api", "user"]:
            return done(json.dumps(PROFILE))
        if args[0] == "api" and args[1].startswith("user/repos"):
            names = sorted(p.relative_to(self.github).as_posix().removesuffix(".git")
                           for p in self.github.glob("*/*.git"))
            return done("\n".join(names) + "\n")
        if args[:2] == ["repo", "clone"]:
            return subprocess.run(["git", "clone", "-q", str(self.github / f"{args[2]}.git"), args[3]],
                                  text=True, capture_output=True)
        return done(rc=1, err=f"fake gh: unknown {args}")


def make_github_repo(env: FakeEnv, full_name: str) -> Path:
    bare = env.github / f"{full_name}.git"
    bare.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    seed = bare.parent / (bare.name + "-seed")
    subprocess.run(["git", "clone", "-q", str(bare), str(seed)], check=True, capture_output=True)
    git(seed, "config", "user.name", "Mentor")
    git(seed, "config", "user.email", "mentor@example.invalid")
    (seed / "README.md").write_text("robot code\n")
    git(seed, "add", "README.md")
    git(seed, "commit", "-q", "-m", "init")
    git(seed, "push", "-q", "origin", "HEAD:main")
    return bare


@pytest.fixture
def tool_root(tmp_path) -> Path:
    """A stand-in for this tool's checkout, in a folder of its own like a real clone."""
    root = tmp_path / "robotics" / "ftc-control-hub-sync"
    root.mkdir(parents=True)
    git(root, "init", "-q")
    return root


def run(env, tool_root, *argv):
    return su.main(list(argv), env=env, tool_root=tool_root)


def gitconfig(env) -> dict:
    out = subprocess.run(["git", "config", "--file", str(env.gitconfig), "--list"],
                         text=True, capture_output=True).stdout
    return dict(line.split("=", 1) for line in out.splitlines())


def test_first_run_end_to_end_on_linux(tmp_path, tool_root):
    env = FakeEnv(tmp_path, answers=["1", "y"], signed_in=False)
    make_github_repo(env, "team12345/robot-code")
    assert run(env, tool_root) == 0, "\n".join(env.output)

    assert ["/usr/bin/gh", "auth", "login", "--hostname", "github.com",
            "--git-protocol", "https", "--web"] in env.calls
    assert gitconfig(env) == {"user.name": "maya-codes",
                              "user.email": "42+maya-codes@users.noreply.github.com",
                              "pull.rebase": "true"}

    robot = tool_root.parent / "robot-code"
    assert (robot / "README.md").read_text() == "robot code\n"
    cfg = json.loads((tool_root / "config.local.json").read_text())
    assert "helper_token" not in cfg  # the extension's setup page pairs and makes it
    assert cfg["code_repo_path"] == robot.resolve().as_posix()
    assert cfg["adb_path"] == "/opt/platform-tools/adb" and cfg["git_path"] == "/usr/bin/git"
    assert cfg["hub_ssid"] == "" and cfg["auto_wifi"] is False

    service = (env.home / ".config/systemd/user/ftc-control-hub-sync.service").read_text()
    assert f'ExecStart="/usr/bin/python3" "{tool_root}/scripts/local_helper.py"' in service
    assert "Environment=PATH=/usr/bin:/opt/platform-tools:" in service
    assert ["systemctl", "--user", "enable", "ftc-control-hub-sync"] in env.calls
    assert ["systemctl", "--user", "restart", "ftc-control-hub-sync"] in env.calls

    text = "\n".join(env.output)
    assert str(tool_root / "extension") in text
    assert "Finish setup" in text and "paste" not in text.lower()


def test_second_run_keeps_token_and_repo(tmp_path, tool_root):
    env = FakeEnv(tmp_path, answers=["1", "n"])
    make_github_repo(env, "team12345/robot-code")
    assert run(env, tool_root) == 0
    # The extension's setup page has since paired and saved a token.
    path = tool_root / "config.local.json"
    token = "k" * 32
    path.write_text(json.dumps({**json.loads(path.read_text()), "helper_token": token,
                                "allowed_origins": ["chrome-extension://abc"]}))

    again = FakeEnv(tmp_path, answers=["y", "n"])  # keep the repo, no autostart
    assert run(again, tool_root) == 0, "\n".join(again.output)
    cfg = json.loads((tool_root / "config.local.json").read_text())
    assert cfg["helper_token"] == token
    assert cfg["allowed_origins"] == ["chrome-extension://abc"]
    assert not any(c[:3] == ["/usr/bin/gh", "repo", "clone"] for c in again.calls)
    assert not any(c[0] == "systemctl" for c in again.calls)
    assert "start it yourself: bash" in "\n".join(again.output)


def test_keeps_other_settings_and_drops_placeholder_token(tmp_path, tool_root):
    (tool_root / "config.local.json").write_text(json.dumps(
        {"helper_token": "REPLACE_ME_with_32+_random_characters", "hub_ssid": "FTC-1-RC",
         "auto_wifi": True}))
    env = FakeEnv(tmp_path)
    robot = tmp_path / "mine"
    robot.mkdir()
    git(robot, "init", "-q")
    assert run(env, tool_root, "--yes", "--robot-repo", str(robot), "--no-autostart") == 0
    cfg = json.loads((tool_root / "config.local.json").read_text())
    assert "helper_token" not in cfg  # so the helper waits for the extension's setup page
    assert cfg["hub_ssid"] == "FTC-1-RC" and cfg["auto_wifi"] is True


def test_local_only_repo(tmp_path, tool_root):
    env = FakeEnv(tmp_path)
    assert run(env, tool_root, "--yes", "--robot-repo", "local", "--no-autostart") == 0
    robot = tool_root.parent / "team-robot-code"
    assert (robot / ".git").is_dir()


@pytest.mark.parametrize("choice,msg", [
    ("abhinavrau/ftc-control-hub-sync", "this tool's repo"),
    ("not-a-repo", "isn't a number from the list"),
])
def test_bad_repo_choices_are_explained(tmp_path, tool_root, choice, msg):
    env = FakeEnv(tmp_path)
    assert run(env, tool_root, "--yes", "--robot-repo", choice) == 1
    assert msg in env.output[-1]


def test_clone_failure_mentions_the_invite(tmp_path, tool_root):
    env = FakeEnv(tmp_path)
    assert run(env, tool_root, "--yes", "--robot-repo", "team/missing") == 1
    assert "accepted the invite" in env.output[-1]


def test_missing_tools_point_at_the_starter(tmp_path, tool_root):
    env = FakeEnv(tmp_path)
    env.which = lambda name: None if name == "adb" else "/usr/bin/" + name
    assert run(env, tool_root, "--yes") == 1
    assert "Missing: adb" in env.output[-1] and "setup.sh" in env.output[-1]


def test_zip_download_hands_over_to_a_fresh_checkout(tmp_path):
    zipped = tmp_path / "Downloads" / "ftc-control-hub-sync-main"
    zipped.mkdir(parents=True)
    env = FakeEnv(tmp_path)
    make_github_repo(env, "abhinavrau/ftc-control-hub-sync")
    assert run(env, zipped, "--yes") == 0, "\n".join(env.output)
    target = env.home / "robotics" / "ftc-control-hub-sync"
    assert (target / ".git").is_dir()
    assert ["/usr/bin/python3", str(target / "scripts" / "setup.py"), "--yes"] in env.calls
    assert not (zipped / "config.local.json").exists()


def test_windows_startup_file(tmp_path, tool_root, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData"))
    env = FakeEnv(tmp_path, system="Windows")
    path, text = su.windows_startup_file(env, tool_root)
    assert path == tmp_path / "AppData/Microsoft/Windows/Start Menu/Programs/Startup/FTC Control Hub Sync helper.cmd"
    assert f'call "{tool_root / "start-helper.cmd"}"\r\n' in text
    assert text.startswith("@echo off\r\n")


def test_mac_launch_agent_is_valid_plist(tmp_path, tool_root):
    env = FakeEnv(tmp_path, system="Darwin")
    tools = {"git": "/usr/bin/git", "adb": "/opt/homebrew/bin/adb", "gh": "/opt/homebrew/bin/gh"}
    path, text = su.mac_launch_agent(env, tool_root, tools)
    assert path.name == "org.ftc.controlhubsync.helper.plist"
    plist = plistlib.loads(text.encode())
    assert plist["ProgramArguments"] == ["/usr/bin/python3", str(tool_root / "scripts" / "local_helper.py")]
    assert plist["RunAtLoad"] is True
    assert plist["EnvironmentVariables"]["PATH"].startswith("/usr/bin:/opt/homebrew/bin:")
    assert "/usr/sbin" in plist["EnvironmentVariables"]["PATH"]  # networksetup lives there


def set_identity(env, name, email):
    env.gitconfig.parent.mkdir(parents=True, exist_ok=True)
    for key, value in (("user.name", name), ("user.email", email)):
        subprocess.run(["git", "config", "--file", str(env.gitconfig), key, value], check=True)


def test_existing_identity_is_kept_unless_the_student_switches(tmp_path):
    env = FakeEnv(tmp_path, answers=[""])  # Enter = keep
    set_identity(env, "Maya Lee", "maya@example.com")
    su.set_git_identity(env, "/usr/bin/git", PROFILE)
    assert gitconfig(env) == {"user.name": "Maya Lee", "user.email": "maya@example.com",
                              "pull.rebase": "true"}
    text = "\n".join(env.output)
    assert "Maya Lee <maya@example.com>" in text and "by Maya Lee" in text
    assert "github.com/settings/emails" in text

    env = FakeEnv(tmp_path, answers=["y"])
    su.set_git_identity(env, "/usr/bin/git", PROFILE)
    assert gitconfig(env)["user.name"] == "maya-codes"
    assert gitconfig(env)["user.email"] == "42+maya-codes@users.noreply.github.com"


def test_yes_mode_keeps_existing_identity(tmp_path):
    env = FakeEnv(tmp_path)
    env.answers_yes = True
    set_identity(env, "Maya Lee", "maya@example.com")
    su.set_git_identity(env, "/usr/bin/git", PROFILE)
    assert gitconfig(env)["user.email"] == "maya@example.com"


def test_identity_already_matching_asks_nothing(tmp_path):
    env = FakeEnv(tmp_path)  # no answers: any question fails the test
    set_identity(env, "maya-codes", "42+maya-codes@users.noreply.github.com")
    su.set_git_identity(env, "/usr/bin/git", PROFILE)
    assert "by maya-codes" in "\n".join(env.output)


def test_only_missing_identity_parts_are_filled_in(tmp_path):
    env = FakeEnv(tmp_path)
    subprocess.run(["git", "config", "--file", str(env.gitconfig), "user.name", "Maya Lee"], check=True)
    su.set_git_identity(env, "/usr/bin/git", PROFILE)
    assert gitconfig(env)["user.name"] == "Maya Lee"
    assert gitconfig(env)["user.email"] == "42+maya-codes@users.noreply.github.com"


def test_sign_in_that_does_not_finish(tmp_path, tool_root):
    env = FakeEnv(tmp_path, signed_in=False)
    real_gh = env._gh

    def gh(args):
        if args[:2] == ["auth", "login"]:
            return subprocess.CompletedProcess(args, 1, "", "")
        return real_gh(args)
    env._gh = gh
    assert run(env, tool_root, "--yes") == 1
    assert "sign-in didn't finish" in env.output[-1]
