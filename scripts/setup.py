#!/usr/bin/env python3
"""Set up this laptop account for FTC Control Hub Sync, in one go.

Run it through the starter for your laptop, which first checks for Python, Git,
adb and GitHub's gh tool and asks before installing any that are missing:

    setup-windows.cmd        (Windows: double-click it, or run it in PowerShell)
    bash setup.sh            (macOS and Fedora)

Then this script, step by step:
  1. signs you in to GitHub (your browser opens) and labels your backups with
     your GitHub username and private noreply email (keeping a Git name and
     email you already set, unless you choose to switch),
  2. makes sure this tool is a Git checkout (the extension loads from it),
  3. lets you pick your team's robot code repo and clones it,
  4. writes config.local.json (the robot repo and where Git and adb are),
  5. starts the helper now and every time you log in (if you say yes),
  6. shows how to add the browser extension. Clicking it the first time opens
     its setup page, which pairs it with the helper (no token to copy).

Run it again any time: it keeps what is already set up.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

TOOL_ROOT = Path(__file__).resolve().parent.parent
TOOL_REPO = "abhinavrau/ftc-control-hub-sync"
HELPER_PORT = 47821
TOKEN_MIN = 24
SERVICE_NAME = "ftc-control-hub-sync"
MAC_LABEL = "org.ftc.controlhubsync.helper"
WINDOWS_STARTUP_NAME = "FTC Control Hub Sync helper.cmd"


class SetupError(Exception):
    """A step failed in a way the student can fix; the message says how."""


@dataclass
class Env:
    """Everything that touches the outside world, so tests can swap it out."""
    answers_yes: bool = False
    system: str = field(default_factory=platform.system)  # Windows, Darwin, Linux
    home: Path = field(default_factory=Path.home)
    python: str = sys.executable
    input: Callable[[str], str] = input
    out: Callable[[str], None] = print

    def run(self, cmd: list[str], *, interactive: bool = False, cwd: Path | None = None,
            stdin: str | None = None) -> subprocess.CompletedProcess:
        """Run a command. Interactive commands share this terminal (gh's sign-in)."""
        if interactive:
            return subprocess.run(cmd, cwd=cwd, text=True)
        return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True,
                              input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL)

    def which(self, name: str) -> str | None:
        return shutil.which(name)

    def helper_running(self) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", HELPER_PORT), timeout=0.5):
                return True
        except OSError:
            return False

    # ---- talking to the student -----------------------------------------------

    def say(self, text: str = "") -> None:
        self.out(text)

    def step(self, n: int, title: str) -> None:
        self.out(f"\n== Step {n} of 6: {title} ==")

    def ask_yes(self, question: str, default: bool = True) -> bool:
        if self.answers_yes:
            return default
        hint = "[Y/n]" if default else "[y/N]"
        while True:
            reply = self.input(f"{question} {hint} ").strip().lower()
            if not reply:
                return default
            if reply in ("y", "yes"):
                return True
            if reply in ("n", "no"):
                return False
            self.out("Please type y or n.")

    def ask_text(self, question: str, default: str = "") -> str:
        if self.answers_yes:
            return default
        shown = f" [{default}]" if default else ""
        reply = self.input(f"{question}{shown} ").strip()
        return reply or default


def ok(cp: subprocess.CompletedProcess) -> bool:
    return cp.returncode == 0


def detail(cp: subprocess.CompletedProcess) -> str:
    return "\n".join(s.strip() for s in (cp.stdout or "", cp.stderr or "") if s and s.strip())


# ---- step 1: tools ------------------------------------------------------------------

def check_tools(env: Env) -> dict[str, str]:
    """Full paths of git, adb and gh. The starters install them; this only checks."""
    if sys.version_info < (3, 10):
        raise SetupError("Python 3.10 or newer is needed. Run the setup starter for "
                         "your laptop (setup-windows.cmd or setup.sh); it installs it.")
    found, missing = {}, []
    for name in ("git", "adb", "gh"):
        path = env.which(name)
        if path:
            found[name] = path
        else:
            missing.append(name)
    if missing:
        raise SetupError(
            f"Missing: {', '.join(missing)}. Run the setup starter for your laptop "
            "(setup-windows.cmd or setup.sh). It checks for these and asks before "
            "installing them.")
    return found


# ---- step 1: GitHub sign-in and Git identity------------------------------------------

def github_sign_in(env: Env, tools: dict[str, str]) -> dict:
    gh = tools["gh"]
    if not ok(env.run([gh, "auth", "status", "--hostname", "github.com"])):
        env.say("Signing in to GitHub. Pick HTTPS if asked; your browser opens to finish.")
        cp = env.run([gh, "auth", "login", "--hostname", "github.com",
                      "--git-protocol", "https", "--web"], interactive=True)
        if not ok(cp):
            raise SetupError("GitHub sign-in didn't finish. Run setup again to retry.")
    cp = env.run([gh, "auth", "setup-git", "--hostname", "github.com"])
    if not ok(cp):
        raise SetupError(f"Couldn't connect Git to your GitHub sign-in: {detail(cp)}")
    cp = env.run([gh, "api", "user"])
    if not ok(cp):
        raise SetupError(f"Couldn't read your GitHub profile: {detail(cp)}")
    profile = json.loads(cp.stdout)
    set_git_identity(env, tools["git"], profile)
    return profile


PRIVATE_EMAIL_SETTINGS = "https://github.com/settings/emails"


def git_identity(profile: dict) -> tuple[str, str]:
    """(name, email) for Git: the GitHub username and GitHub's private noreply address.

    Not the profile's real name, so a public repo's history shows no student's
    name or email, only usernames that GitHub already shows on the team page."""
    login = profile["login"]
    return login, f"{profile['id']}+{login}@users.noreply.github.com"


def set_git_identity(env: Env, git: str, profile: dict) -> None:
    """Label backups with the GitHub username, keeping a name/email the student already set
    unless they choose to switch."""
    def current(key: str) -> str:
        cp = env.run([git, "config", "--global", "--get", key])
        return cp.stdout.strip() if ok(cp) else ""

    name, email = git_identity(profile)
    old_name, old_email = current("user.name"), current("user.email")
    wanted = {"user.name": name, "user.email": email}
    if old_name and old_email and (old_name, old_email) != (name, email):
        env.say(f"Git already labels your work as: {old_name} <{old_email}>")
        env.say(f"Your GitHub username and private email would be: {name} <{email}>")
        env.say("With those, your real name and email stay out of the team's history,")
        env.say("which matters if the robot code repo is ever made public.")
        if not env.ask_yes("Switch to your GitHub username and private email?", default=False):
            wanted = {}
            name = old_name
    else:  # fill in only what isn't set yet
        if old_name:
            wanted.pop("user.name")
            name = old_name
        if old_email:
            wanted.pop("user.email")
    for key, value in (*wanted.items(), ("pull.rebase", "true")):
        cp = env.run([git, "config", "--global", key, value])
        if not ok(cp):
            raise SetupError(f"Couldn't set Git's {key}: {detail(cp)}")
    env.say(f"Signed in to GitHub as {profile['login']}. Your backups will say: by {name}")
    env.say("To keep your email private on GitHub's website too, turn on")
    env.say(f'"Keep my email addresses private" at {PRIVATE_EMAIL_SETTINGS}')
    return profile


# ---- step 2: this tool as a Git checkout ------------------------------------------------

def is_checkout(env: Env, git: str, folder: Path) -> bool:
    return folder.is_dir() and ok(env.run([git, "-C", str(folder), "rev-parse", "--git-dir"]))


def ensure_tool_checkout(env: Env, tools: dict[str, str], tool_root: Path) -> Path | None:
    """The tool folder, or None when setup moved on to a fresh checkout (already done)."""
    if is_checkout(env, tools["git"], tool_root):
        env.say(f"Using this tool's Git checkout: {tool_root}")
        return tool_root
    env.say("This copy of the tool isn't a Git checkout (it was probably downloaded as a "
            "ZIP). The extension should load from a checkout so it can be updated with "
            "'git pull', so setup will get one.")
    default = str(env.home / "robotics" / "ftc-control-hub-sync")
    target = Path(env.ask_text("Where should it go?", default)).expanduser()
    if not is_checkout(env, tools["git"], target):
        if target.exists() and any(target.iterdir()):
            raise SetupError(f"{target} already exists and isn't empty. Pick another folder.")
        target.parent.mkdir(parents=True, exist_ok=True)
        cp = env.run([tools["gh"], "repo", "clone", TOOL_REPO, str(target)])
        if not ok(cp):
            raise SetupError(f"Couldn't download the tool from GitHub: {detail(cp)}")
    env.say(f"Continuing setup from {target}")
    return target


# ---- step 3: the robot code repo -------------------------------------------------------

def read_config(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SetupError(f"{path} isn't valid JSON ({e}). Fix or delete it, then run setup again.")
    return data if isinstance(data, dict) else {}


def list_team_repos(env: Env, gh: str) -> list[str]:
    cp = env.run([gh, "api", "user/repos?affiliation=owner,collaborator,organization_member"
                  "&sort=pushed&per_page=50", "--jq", ".[].full_name"])
    if not ok(cp):
        return []
    return [r for r in cp.stdout.split() if r.lower() != TOOL_REPO.lower()]


def choose_robot_repo(env: Env, tools: dict[str, str], tool_root: Path, current: str,
                      wanted: str | None) -> Path:
    git = tools["git"]
    if current and not wanted:
        here = Path(current).expanduser()
        if is_checkout(env, git, here) and env.ask_yes(f"Keep using the robot code repo at {here}?"):
            return here
    choice = wanted
    if not choice:
        repos = list_team_repos(env, tools["gh"])
        env.say("Which repo holds your team's robot code? (Not this tool's repo.)")
        for i, name in enumerate(repos, 1):
            env.say(f"  {i}. {name}")
        env.say("Type a number, OWNER/NAME, a folder that's already a Git repo, or 'local' "
                "for a repo on this laptop only (no GitHub).")
        choice = env.ask_text(">", "1" if repos else "local")
        if choice.isdigit() and 1 <= int(choice) <= len(repos):
            choice = repos[int(choice) - 1]
    parent = tool_root.parent
    if choice == "local":
        target = parent / "team-robot-code"
        if not is_checkout(env, git, target):
            target.mkdir(parents=True, exist_ok=True)
            cp = env.run([git, "init", "-q", str(target)])
            if not ok(cp):
                raise SetupError(f"Couldn't make the local repo: {detail(cp)}")
        return target
    as_path = Path(choice).expanduser()
    if as_path.is_dir():
        if not is_checkout(env, git, as_path):
            raise SetupError(f"{as_path} isn't a Git repo.")
        return as_path
    if not choice.startswith("https://") and choice.count("/") != 1:
        raise SetupError(f"'{choice}' isn't a number from the list, OWNER/NAME, or a folder.")
    name = choice.rstrip("/").removesuffix(".git").rsplit("/", 1)[-1]
    if name.lower() == TOOL_REPO.split("/")[1]:
        raise SetupError("That's this tool's repo. Pick your team's robot code repo.")
    target = parent / name
    if is_checkout(env, git, target):
        env.say(f"Already downloaded: {target}")
        return target
    env.say(f"Downloading {choice} to {target}")
    cp = env.run([tools["gh"], "repo", "clone", choice, str(target)])
    if not ok(cp):
        raise SetupError(f"Couldn't download {choice}: {detail(cp)}\n"
                         "Check that you accepted the invite to that repo on GitHub.")
    return target


# ---- step 4: config.local.json -----------------------------------------------------------

def _good_token(token) -> bool:
    return isinstance(token, str) and len(token) >= TOKEN_MIN and not token.startswith("REPLACE_ME")


def write_config(env: Env, tool_root: Path, config: dict, repo: Path, tools: dict[str, str]) -> dict:
    cfg = dict(config)
    # The token is the extension's business now: its setup page has the helper make one
    # and pair with it. Keep a good one (a browser may already have it); drop a bad one,
    # so the helper waits for that setup page instead of refusing to start.
    token = cfg.get("helper_token")
    if "helper_token" in cfg and not _good_token(token):
        del cfg["helper_token"]
    cfg["code_repo_path"] = repo.resolve().as_posix()
    # Full paths, so the helper finds them when it starts at login with a short PATH.
    cfg["git_path"] = tools["git"]
    cfg["adb_path"] = tools["adb"]
    for key, value in (("auto_wifi", False), ("hub_ssid", ""), ("internet_ssid", ""),
                       ("auto_push", False), ("backup_keep", 20)):
        cfg.setdefault(key, value)
    if env.system == "Darwin":
        cfg.setdefault("macos_wifi_device", "en0")
    path = tool_root / "config.local.json"
    path.write_text(json.dumps(cfg, indent=4) + "\n", encoding="utf-8")
    env.say(f"Wrote {path}")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import local_helper
        # Check everything but the token, which may not exist yet.
        local_helper.build_config({**cfg, "helper_token": token if _good_token(token) else "x" * TOKEN_MIN},
                                  tool_root)
    except Exception as e:  # ConfigError, or an old helper
        raise SetupError(f"The helper won't accept this config: {e}")
    finally:
        sys.path.pop(0)
    return cfg


# ---- step 5: start the helper at login ----------------------------------------------------

def helper_command(env: Env, tool_root: Path) -> list[str]:
    return [env.python, str(tool_root / "scripts" / "local_helper.py")]


def service_path(tools: dict[str, str]) -> str:
    dirs = []
    for p in tools.values():
        d = str(Path(p).parent)
        if d not in dirs:
            dirs.append(d)
    return os.pathsep.join(dirs + ["/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"])


def windows_startup_file(env: Env, tool_root: Path) -> tuple[Path, str]:
    appdata = Path(os.environ.get("APPDATA", env.home / "AppData" / "Roaming"))
    path = appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / WINDOWS_STARTUP_NAME
    text = ("@echo off\r\n"
            "rem Starts the FTC Control Hub Sync helper at login. Made by setup.py.\r\n"
            f'call "{tool_root / "start-helper.cmd"}"\r\n')
    return path, text


def mac_launch_agent(env: Env, tool_root: Path, tools: dict[str, str]) -> tuple[Path, str]:
    path = env.home / "Library" / "LaunchAgents" / f"{MAC_LABEL}.plist"
    log = env.home / "Library" / "Logs" / f"{SERVICE_NAME}.log"
    args = "".join(f"\n        <string>{_xml(a)}</string>" for a in helper_command(env, tool_root))
    text = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{MAC_LABEL}</string>
    <key>ProgramArguments</key>
    <array>{args}
    </array>
    <key>WorkingDirectory</key>
    <string>{_xml(str(tool_root))}</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>{_xml(service_path(tools))}</string>
    </dict>
    <key>RunAtLoad</key>
    <true/>
    <key>StandardOutPath</key>
    <string>{_xml(str(log))}</string>
    <key>StandardErrorPath</key>
    <string>{_xml(str(log))}</string>
</dict>
</plist>
"""
    return path, text


def _xml(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def linux_service(env: Env, tool_root: Path, tools: dict[str, str]) -> tuple[Path, str]:
    path = env.home / ".config" / "systemd" / "user" / f"{SERVICE_NAME}.service"
    exec_start = " ".join(_systemd_quote(a) for a in helper_command(env, tool_root))
    text = f"""[Unit]
Description=FTC Control Hub Sync helper

[Service]
ExecStart={exec_start}
WorkingDirectory={tool_root}
Environment=PATH={service_path(tools)}

[Install]
WantedBy=default.target
"""
    return path, text


def _systemd_quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def manual_start_hint(env: Env, tool_root: Path) -> str:
    if env.system == "Windows":
        return f'double-click {tool_root / "start-helper.cmd"}'
    if env.system == "Darwin":
        return f'double-click {tool_root / "start-helper.command"} (or run: bash start-helper.sh)'
    return f'bash "{tool_root / "start-helper.sh"}"'


def set_up_autostart(env: Env, tool_root: Path, tools: dict[str, str]) -> str:
    """Install the login item and (re)start the helper. Returns where its messages go."""
    if not env.ask_yes("Start the helper now and every time you log in?"):
        return f"not started; start it yourself: {manual_start_hint(env, tool_root)}"
    if env.system == "Windows":
        path, text = windows_startup_file(env, tool_root)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        if env.helper_running():
            env.say("A helper is already running. Close its window so it picks up the new "
                    "settings; it starts again next time you log in (or double-click the "
                    f"startup file: {path}).")
        else:
            env.run(["cmd", "/c", "start", "", str(path)])
        return "its own window, titled FTC Control Hub Sync helper"
    if env.system == "Darwin":
        path, text = mac_launch_agent(env, tool_root, tools)
        path.parent.mkdir(parents=True, exist_ok=True)
        (env.home / "Library" / "Logs").mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        domain = f"gui/{os.getuid()}"
        env.run(["launchctl", "bootout", domain, str(path)])  # fine if it wasn't loaded
        cp = env.run(["launchctl", "bootstrap", domain, str(path)])
        if not ok(cp):
            raise SetupError(f"Couldn't start the helper with launchctl: {detail(cp)}")
        return f"the log file {env.home / 'Library' / 'Logs' / (SERVICE_NAME + '.log')}"
    path, text = linux_service(env, tool_root, tools)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    for cmd in (["systemctl", "--user", "daemon-reload"],
                ["systemctl", "--user", "enable", SERVICE_NAME],
                ["systemctl", "--user", "restart", SERVICE_NAME]):
        cp = env.run(cmd)
        if not ok(cp):
            raise SetupError(f"Couldn't start the helper with systemd ({' '.join(cmd)}): "
                             f"{detail(cp)}\nStart it yourself: {manual_start_hint(env, tool_root)}")
    return f"journalctl --user -u {SERVICE_NAME} -f"


# ---- step 6: the extension ----------------------------------------------------------------

def extension_steps(env: Env, tool_root: Path) -> None:
    folder = tool_root / "extension"
    env.say(f"""Last part, in Chrome or Edge (a script isn't allowed to do this one):
  1. Go to chrome://extensions (or edge://extensions).
  2. Turn on Developer mode (top right).
  3. Click Load unpacked and pick this folder:
       {folder}
  4. Pin Salsanator from the puzzle-piece menu, then click it.
  5. A Set up Salsanator page opens. Check your robot code folder and Wi-Fi
     names, then click Finish setup. There's no token to copy.""")
    env.say("Firefox? See the README: it loads from extension/manifest.json instead.")


# ---- main -----------------------------------------------------------------------------------

def run_setup(env: Env, tool_root: Path, args: argparse.Namespace, argv: list[str]) -> int:
    env.step(1, "Check tools and sign in to GitHub")
    tools = check_tools(env)
    github_sign_in(env, tools)

    env.step(2, "Get this tool as a Git checkout")
    checkout = ensure_tool_checkout(env, tools, tool_root)
    if checkout is not None and checkout.resolve() != tool_root.resolve():
        # Hand over to the checkout's own copy of this script, so every path points there.
        cp = env.run([env.python, str(checkout / "scripts" / "setup.py"), *argv], interactive=True)
        return cp.returncode

    env.step(3, "Pick your team's robot code repo")
    config = read_config(tool_root / "config.local.json")
    repo = choose_robot_repo(env, tools, tool_root, str(config.get("code_repo_path") or ""),
                             args.robot_repo)
    env.say(f"Robot code repo: {repo}")

    env.step(4, "Write the settings file")
    write_config(env, tool_root, config, repo, tools)

    env.step(5, "Start the helper")
    where = "not started" if args.no_autostart else set_up_autostart(env, tool_root, tools)
    if args.no_autostart:
        env.say(f"Skipped. Start it yourself: {manual_start_hint(env, tool_root)}")
    else:
        env.say(f"Helper messages: {where}")

    env.step(6, "Add the browser extension")
    extension_steps(env, tool_root)
    env.say("\nAll set. Run this setup again any time; it keeps what's already done.")
    return 0


def main(argv: list[str] | None = None, env: Env | None = None,
         tool_root: Path = TOOL_ROOT) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description="Set up FTC Control Hub Sync for this laptop account.")
    parser.add_argument("--yes", action="store_true",
                        help="accept every default without asking")
    parser.add_argument("--robot-repo", metavar="OWNER/NAME|FOLDER|local",
                        help="the team's robot code repo, instead of picking from a list")
    parser.add_argument("--no-autostart", action="store_true",
                        help="don't start the helper at login")
    args = parser.parse_args(argv)
    env = env or Env()
    env.answers_yes = env.answers_yes or args.yes
    try:
        return run_setup(env, tool_root, args, argv)
    except SetupError as e:
        env.say(f"\n[!] {e}")
        return 1
    except KeyboardInterrupt:
        env.say("\nStopped. Run setup again to pick up where you left off.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
