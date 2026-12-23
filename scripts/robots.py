"""Which Control Hub is which robot, for teams with more than one robot.

Every robot keeps its code in its own folder of the robot repo,
robots/<robot name>/ (blocks/, java/, blocks-docs/, robot-config/), and
robots.json at the top of the repo says which Hubs belong to which robot.
A Hub is known by its serial number, which never changes, unlike its name
and Wi-Fi name. A robot can have several Hubs over time (a broken Hub
replaced), and the team can rename a robot; robots.json keeps its former
names so older backups can still be found.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from urllib.parse import quote

ROBOTS_FILE = "robots.json"
ROBOTS_DIR = "robots"
INDEX_FILE = "README.md"
NAME_MAX = 40
# A folder name that is safe on Windows, macOS and Linux, and in a git path.
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.()#+-]*")
SERIAL_RE = re.compile(r"[A-Za-z0-9]{4,64}")
WINDOWS_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}


class RobotsError(ValueError):
    """robots.json can't be read, or a name isn't allowed. The message is for the student."""


def check_name(name: object) -> str:
    """The robot name, trimmed, or RobotsError saying what's wrong with it."""
    if not isinstance(name, str) or not name.strip():
        raise RobotsError("Type a name for the robot.")
    name = name.strip()
    if len(name) > NAME_MAX:
        raise RobotsError(f"Robot names can be at most {NAME_MAX} characters.")
    if not NAME_RE.fullmatch(name) or name.endswith((".", " ")) or "  " in name:
        raise RobotsError("Robot names can use letters, numbers, spaces and - _ . ( ) # +, "
                          "and must start with a letter or number.")
    if name.split(".")[0].lower() in WINDOWS_RESERVED:
        raise RobotsError(f'"{name}" can\'t be a folder name on Windows. Pick another name.')
    return name


def name_from_hub(hub_name: str | None, serial: str) -> str:
    """A robot name made from the Hub's name (its Wi-Fi name, like 17346-RC), or its serial number."""
    cleaned = re.sub(r"[^A-Za-z0-9 _.()#+-]+", "-", (hub_name or "").strip())
    cleaned = re.sub(r"[- ]{2,}", "-", cleaned).strip(" .-_")[:NAME_MAX].strip(" .")
    try:
        return check_name(cleaned)
    except RobotsError:
        return f"Control Hub {serial[-4:]}"


@dataclass
class Robot:
    name: str
    hubs: list[str] = field(default_factory=list)
    former_names: list[str] = field(default_factory=list)

    @property
    def folder(self) -> str:
        """Its folder in the robot repo."""
        return f"{ROBOTS_DIR}/{self.name}"

    def folders(self) -> list[str]:
        """Every folder it has had, to find all of its backups."""
        return [self.folder] + [f"{ROBOTS_DIR}/{n}" for n in self.former_names]


@dataclass
class Robots:
    robots: list[Robot] = field(default_factory=list)

    @classmethod
    def loads(cls, text: str | None) -> Robots:
        """Read robots.json. A missing file (None or empty) means no robots yet."""
        if not text or not text.strip():
            return cls()
        try:
            raw = json.loads(text)
        except ValueError as e:
            raise RobotsError(f"{ROBOTS_FILE} in the robot repo isn't valid JSON: {e}") from e
        items = raw.get("robots") if isinstance(raw, dict) else None
        if not isinstance(items, list):
            raise RobotsError(f'{ROBOTS_FILE} in the robot repo needs a "robots" list.')
        out = cls()
        for item in items:
            if not isinstance(item, dict):
                raise RobotsError(f"{ROBOTS_FILE}: each robot must be an object.")
            hubs = item.get("controlHubs", [])
            former = item.get("formerNames", [])
            if not (isinstance(hubs, list) and all(isinstance(h, str) and SERIAL_RE.fullmatch(h) for h in hubs)):
                raise RobotsError(f"{ROBOTS_FILE}: controlHubs must be a list of serial numbers.")
            if not (isinstance(former, list) and all(isinstance(n, str) for n in former)):
                raise RobotsError(f"{ROBOTS_FILE}: formerNames must be a list of names.")
            try:
                name = check_name(item.get("name"))
            except RobotsError as e:
                raise RobotsError(f"{ROBOTS_FILE}: {e}") from e
            if out.by_name(name):
                raise RobotsError(f'{ROBOTS_FILE}: two robots are named "{name}".')
            out.robots.append(Robot(name, list(dict.fromkeys(hubs)), list(dict.fromkeys(former))))
        return out

    def dumps(self) -> str:
        items = []
        for r in self.robots:
            item: dict = {"name": r.name, "controlHubs": r.hubs}
            if r.former_names:
                item["formerNames"] = r.former_names
            items.append(item)
        return json.dumps({
            "about": "Made by Salsanator: which Control Hubs (by serial number) belong to which "
                     "robot. Each robot's code is in robots/<name>/. Rename robots from the "
                     "extension's More options, not here.",
            "robots": items,
        }, indent=2) + "\n"

    def names(self) -> list[str]:
        return [r.name for r in self.robots]

    def by_name(self, name: str) -> Robot | None:
        # casefold: macOS and Windows folders don't tell Dumbo from dumbo.
        return next((r for r in self.robots if r.name.casefold() == name.casefold()), None)

    def by_hub(self, serial: str) -> Robot | None:
        return next((r for r in self.robots if serial in r.hubs), None)

    def _free(self, name: str, keep: Robot | None = None) -> None:
        other = self.by_name(name)
        if other is not None and other is not keep:
            raise RobotsError(f'There is already a robot named "{other.name}".')
        for r in self.robots:  # its old folder holds history; reusing it would mix two robots
            if r is not keep and any(n.casefold() == name.casefold() for n in r.former_names):
                raise RobotsError(f'"{name}" was {r.name}\'s name before. Pick another name.')

    def unique_name(self, base: str) -> str:
        """base, or base 2, base 3... when it's taken."""
        for i in range(1, 1000):
            name = base if i == 1 else f"{base[:NAME_MAX - 4].rstrip(' .')} {i}"
            try:
                self._free(name)
                return name
            except RobotsError:
                continue
        raise RobotsError("Too many robots with that name.")

    def add(self, name: str, serial: str) -> Robot:
        """A new robot, with this Hub."""
        name = check_name(name)
        self._free(name)
        self._take_hub(serial)
        robot = Robot(name, [serial])
        self.robots.append(robot)
        return robot

    def add_hub(self, robot: Robot, serial: str) -> None:
        """This Hub now belongs to robot (a replaced Hub, or one moved between robots)."""
        self._take_hub(serial)
        robot.hubs.append(serial)

    def _take_hub(self, serial: str) -> None:
        if not SERIAL_RE.fullmatch(serial):
            raise RobotsError(f"{serial!r} isn't a Control Hub serial number.")
        for r in self.robots:
            if serial in r.hubs:
                r.hubs.remove(serial)

    def rename(self, robot: Robot, new: str) -> str:
        """Rename robot. Returns its old folder."""
        new = check_name(new)
        old = robot.folder
        if new == robot.name:
            return old
        if new.casefold() == robot.name.casefold():
            # macOS and Windows folders can't tell Dumbo from dumbo, so git can't move one to the other.
            raise RobotsError("A new name must differ by more than capital letters: on Windows and Mac "
                              "laptops they'd be the same folder. Rename it to another name first.")
        self._free(new, keep=robot)
        if robot.name not in robot.former_names:
            robot.former_names.append(robot.name)
        # Only an exact match goes: git's paths are case-sensitive, so robots/Dumbo's history stays Dumbo's.
        robot.former_names = [n for n in robot.former_names if n != new]
        robot.name = new
        return old

    def same_robot(self, other: Robots, robot: Robot) -> Robot | None:
        """robot as it was listed in other (robots.json at an older commit).

        By name first: its names are its own (no robot may take another's current or
        former name), while a Hub can move between robots. Then by Hub, for a
        robots.json edited by hand.
        """
        for name in [robot.name, *reversed(robot.former_names)]:
            found = other.by_name(name)
            if found is not None:
                return found
        for hub in robot.hubs:
            found = other.by_hub(hub)
            if found is not None and self.owner_of(found.name) in (None, robot):
                return found
        return None

    def owner_of(self, name: str) -> Robot | None:
        """The robot that has or had this name."""
        return next((r for r in self.robots
                     if any(n.casefold() == name.casefold() for n in [r.name, *r.former_names])), None)


def merge(ours: Robots, theirs: Robots) -> Robots:
    """Both laptops' robots.json, when two laptops changed it before either pushed.

    A robot in both (same name) keeps every Hub and former name either had.
    """
    out = Robots.loads(ours.dumps())
    for robot in theirs.robots:
        mine = out.by_name(robot.name)
        if mine is None:
            out.robots.append(Robot(robot.name, [h for h in robot.hubs if out.by_hub(h) is None],
                                    list(robot.former_names)))
            continue
        mine.hubs += [h for h in robot.hubs if h not in mine.hubs and out.by_hub(h) is None]
        mine.former_names += [n for n in robot.former_names if n not in mine.former_names]
    return out


def index(robots: Robots, has_pages: dict[str, bool]) -> str:
    """robots/README.md: the list of robots, which GitHub shows when the folder is opened."""
    def link(path: str) -> str:
        return "/".join(quote(p) for p in path.split("/"))

    lines = [
        "# Robots",
        "",
        "_Salsanator keeps this list. Rename a robot from the extension's **More options**._",
        "",
        "| Robot | Blocks programs | Control Hubs |",
        "| --- | --- | --- |",
    ]
    for r in sorted(robots.robots, key=lambda r: r.name.casefold()):
        pages = f"[pages]({link(r.name + '/blocks-docs/')})" if has_pages.get(r.name) else ""
        hubs = ", ".join(f"`{h}`" for h in r.hubs)
        lines.append(f"| [{r.name}]({link(r.name + '/')}) | {pages} | {hubs} |")
    return "\n".join(lines) + "\n"
