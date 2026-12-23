"""More than one robot: each Hub's backups in its own robots/<name>/ folder."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import robots as rr  # noqa: E402
from conftest import ROBOT, TEAMCODE, git  # noqa: E402
from fakehub import FAKE_SERIAL, HUB_WIFI_PASSWORD  # noqa: E402

JAVA = "java/src/org/firstinspires/ftc/teamcode"
HUB2 = "secondhub0000002"
HUB3 = "replacement00003"


# ---- the registry on its own --------------------------------------------------------

@pytest.mark.parametrize("name", ["Dumbo", "17346-RC", "Arm bot (v2)", "Robot #1", "a.b_c+d"])
def test_good_robot_names(name):
    assert rr.check_name(f"  {name} ") == name


@pytest.mark.parametrize("name", ["", "  ", "../x", "a/b", "a\\b", ".hidden", "Dumbo.", "two  spaces",
                                  "x" * 41, "CON", "nul.txt", "a|b", "ünïcode", None, 3])
def test_bad_robot_names(name):
    with pytest.raises(rr.RobotsError):
        rr.check_name(name)


def test_names_made_from_the_hub():
    assert rr.name_from_hub("17346-CH-G", "f73aaa8d602ea1a2") == "17346-CH-G"
    assert rr.name_from_hub("  Team/12345: RC  ", "f73aaa8d602ea1a2") == "Team-12345-RC"
    assert rr.name_from_hub(None, "f73aaa8d602ea1a2") == "Control Hub a1a2"
    assert rr.name_from_hub("///", "f73aaa8d602ea1a2") == "Control Hub a1a2"


def test_add_find_rename_and_reload():
    reg = rr.Robots()
    dumbo = reg.add("Dumbo", "hub0001")
    assert reg.by_hub("hub0001") is dumbo and reg.by_name("dumbo") is dumbo
    assert dumbo.folder == "robots/Dumbo"
    assert reg.unique_name("dumbo") == "dumbo 2"
    with pytest.raises(rr.RobotsError, match="already a robot"):
        reg.add("DUMBO", "hub0002")
    mini = reg.add("Mini", "hub0002")
    # A Hub moves to another robot: it's no longer the first one's.
    reg.add_hub(dumbo, "hub0002")
    assert reg.by_hub("hub0002") is dumbo and mini.hubs == []
    assert reg.rename(dumbo, "Big Dumbo") == "robots/Dumbo"
    assert dumbo.folders() == ["robots/Big Dumbo", "robots/Dumbo"]
    # Its old name stays its own: its old folder holds its history.
    with pytest.raises(rr.RobotsError, match="was Big Dumbo's name"):
        reg.rename(mini, "Dumbo")
    reg.rename(dumbo, "Dumbo")  # taking its own old name back is fine
    assert dumbo.former_names == ["Big Dumbo"]
    again = rr.Robots.loads(reg.dumps())
    assert [(r.name, r.hubs, r.former_names) for r in again.robots] == [
        ("Dumbo", ["hub0001", "hub0002"], ["Big Dumbo"]), ("Mini", [], [])]


@pytest.mark.parametrize("text", ["{", "[]", '{"robots": {}}', '{"robots": [{"name": "../x"}]}',
                                  '{"robots": [{"name": "A"}, {"name": "a"}]}',
                                  '{"robots": [{"name": "A", "controlHubs": ["x y"]}]}'])
def test_broken_robots_json(text):
    with pytest.raises(rr.RobotsError):
        rr.Robots.loads(text)


def test_same_robot_at_an_older_commit():
    now = rr.Robots.loads(json.dumps({"robots": [
        {"name": "Dumbo", "controlHubs": ["hub0001", "hub0003"], "formerNames": ["Old"]}]}))
    by_hub = rr.Robots.loads(json.dumps({"robots": [{"name": "Old", "controlHubs": ["hub0001"]}]}))
    assert now.same_robot(by_hub, now.robots[0]).name == "Old"
    by_name = rr.Robots.loads(json.dumps({"robots": [{"name": "Old", "controlHubs": []}]}))
    assert now.same_robot(by_name, now.robots[0]).name == "Old"
    assert now.same_robot(rr.Robots(), now.robots[0]) is None


def test_robot_list_page():
    reg = rr.Robots()
    reg.add("Arm bot #2", "hub0001")
    reg.add("Mini", "hub0002")
    page = rr.index(reg, {"Arm bot #2": True})
    assert "| [Arm bot #2](Arm%20bot%20%232/) | [pages](Arm%20bot%20%232/blocks-docs/) | `hub0001` |" in page
    assert "| [Mini](Mini/) |  | `hub0002` |" in page


# ---- with the helper and the fake Hub --------------------------------------------------

def seed(hub, tag: str = "v1") -> None:
    hub.put("/sdcard/FIRST/blocks/Drive.blk", f"<xml>{tag}</xml>")
    hub.put("/sdcard/FIRST/blocks/Drive.js", f"// {tag}")
    hub.put(f"{TEAMCODE}/Auto.java", f"class Auto {{}} // {tag}\n")


def files_in(repo: Path, folder: str) -> list[str]:
    cut = len(folder) + 1
    return sorted(t[cut:] for t in git(repo, "ls-files", folder).splitlines())


def test_first_hub_becomes_a_robot_named_after_it(client, hub, robot_repo):
    seed(hub)
    status, payload = client.sync()
    assert status == 200 and payload["robot"] == "FTC-TEST-RC", payload
    assert files_in(robot_repo, ROBOT) == ["blocks/Drive.blk", "blocks/Drive.js", f"{JAVA}/Auto.java"]
    reg = json.loads((robot_repo / "robots.json").read_text())
    assert reg["robots"] == [{"name": "FTC-TEST-RC", "controlHubs": [FAKE_SERIAL]}]
    assert "[FTC-TEST-RC](FTC-TEST-RC/)" in (robot_repo / "robots" / "README.md").read_text()
    assert {"robots.json", "robots/README.md"} <= set(git(robot_repo, "ls-files").splitlines())
    # One robot: the history says what changed, not which robot.
    assert payload["commitMessage"] == "Tuned intake - tested on bot"
    # The Hub's info file has its Wi-Fi password; nothing of it is kept.
    for f in robot_repo.rglob("*"):
        if f.is_file() and ".git" not in f.relative_to(robot_repo).parts:
            assert HUB_WIFI_PASSWORD.encode() not in f.read_bytes(), f
    assert client.post("/hub-status", {})[1]["robot"] == {"name": "FTC-TEST-RC", "known": True}


def test_another_hub_asks_new_robot_or_new_hub(start_helper, hub, robot_repo):
    client, _ = start_helper()
    seed(hub)
    assert client.sync()[0] == 200
    first = git(robot_repo, "rev-parse", "HEAD")
    hub.set(serial=HUB2, device_name="17346-RC-B")
    seed(hub, "mini")
    status, payload = client.sync()
    assert status == 409 and payload["code"] == "new_hub", payload
    assert payload["suggestedName"] == "17346-RC-B" and payload["robots"] == ["FTC-TEST-RC"]
    assert git(robot_repo, "rev-parse", "HEAD") == first  # nothing backed up
    status, payload = client.post("/hub-status", {"blocksProgram": "Drive"})
    assert status == 200 and payload["robot"] == {
        "name": None, "known": False, "suggestedName": "17346-RC-B", "robots": ["FTC-TEST-RC"]}
    assert payload["blocks"]["matchesBackup"] is False and payload["blocks"]["lastBackup"] is None
    # Restoring onto a Hub Salsanator doesn't know would guess the robot: it refuses.
    status, payload = client.post("/restore", {"commitHash": first[:7], "newName": "R", "files": ["blocks/Drive.blk"]})
    assert status == 409 and payload["code"] == "new_hub"

    status, payload = client.post("/robots/assign", {"newRobot": "Mini"})
    assert status == 200 and payload["robot"] == "Mini" and payload["committed"], payload
    assert git(robot_repo, "log", "-1", "--format=%s") == "Add robot Mini"
    assert sorted(git(robot_repo, "show", "--name-only", "--format=", "HEAD").splitlines()) == [
        "robots.json", "robots/README.md"]
    status, payload = client.sync(note="Mini drive")
    assert status == 200 and payload["robot"] == "Mini"
    assert payload["commitMessage"] == "Mini: Mini drive - tested on bot"
    assert git(robot_repo, "show", "HEAD:robots/Mini/blocks/Drive.blk") == "<xml>mini</xml>"
    # The first robot's code is untouched by the second robot's backup.
    assert git(robot_repo, "show", f"HEAD:{ROBOT}/blocks/Drive.blk") == "<xml>v1</xml>"
    assert all(p.startswith("robots/Mini/") or p.startswith("robots") and "/" not in p[7:]
               for p in git(robot_repo, "show", "--name-only", "--format=", "HEAD").splitlines())

    # Each robot's backup list has only its own backups.
    mini = [c["message"] for c in client.get("/commits?robot=Mini")[1]["commits"]]
    first_robot = [c["message"] for c in client.get("/commits?robot=FTC-TEST-RC")[1]["commits"]]
    assert mini == ["Mini: Mini drive - tested on bot"]
    assert first_robot == ["Tuned intake - tested on bot"]
    assert client.get("/commits?robot=Nobody")[0] == 404


def test_a_replacement_hub_keeps_the_robots_history(client, hub, robot_repo):
    seed(hub)
    assert client.sync()[0] == 200
    hub.set(serial=HUB3, device_name="New hub")
    assert client.sync()[1]["code"] == "new_hub"
    status, payload = client.post("/robots/assign", {"robot": "ftc-test-rc"})
    assert status == 200 and payload["robot"] == "FTC-TEST-RC", payload
    assert git(robot_repo, "log", "-1", "--format=%s") == "FTC-TEST-RC has a new Control Hub"
    seed(hub, "v2")
    status, payload = client.sync()
    assert status == 200 and payload["robot"] == "FTC-TEST-RC"
    assert git(robot_repo, "show", f"HEAD:{ROBOT}/blocks/Drive.blk") == "<xml>v2</xml>"
    reg = json.loads((robot_repo / "robots.json").read_text())
    assert reg["robots"][0]["controlHubs"] == [FAKE_SERIAL, HUB3]


def test_rename_moves_the_folder_and_old_backups_still_restore(client, hub, robot_repo):
    seed(hub)
    old_commit = client.sync()[1]["commitHash"]
    status, payload = client.post("/robots/rename", {"from": "FTC-TEST-RC", "to": "Dumbo"})
    assert status == 200 and payload["committed"], payload
    assert git(robot_repo, "log", "-1", "--format=%s") == "Rename robot FTC-TEST-RC to Dumbo"
    moved = git(robot_repo, "show", "-M", "--name-status", "--format=", "HEAD").splitlines()
    assert any(line.startswith("R100") and "robots/Dumbo/blocks/Drive.blk" in line for line in moved), moved
    assert not (robot_repo / ROBOT).exists()
    reg = json.loads((robot_repo / "robots.json").read_text())
    assert reg["robots"] == [{"name": "Dumbo", "controlHubs": [FAKE_SERIAL], "formerNames": ["FTC-TEST-RC"]}]

    seed(hub, "v2")
    assert client.sync()[1]["robot"] == "Dumbo"
    assert files_in(robot_repo, "robots/Dumbo") == ["blocks/Drive.blk", "blocks/Drive.js", f"{JAVA}/Auto.java"]
    # Backups from before the rename are still Dumbo's, and restore from the old folder.
    messages = [c["message"] for c in client.get("/commits?robot=Dumbo")[1]["commits"]]
    assert messages[-1] == "Tuned intake - tested on bot" and len(messages) == 3
    status, payload = client.get(f"/commits/{old_commit}/files?robot=Dumbo")
    assert status == 200 and [f["path"] for f in payload["files"]] == ["blocks/Drive.blk", f"{JAVA}/Auto.java"]
    status, payload = client.post("/restore", {"commitHash": old_commit, "newName": "Old", "robot": "Dumbo",
                                               "files": ["blocks/Drive.blk"]})
    assert status == 200 and payload["restoredFiles"] == ["Old_Drive.blk", "Old_Drive.js"], payload
    assert hub.read("/sdcard/FIRST/blocks/Old_Drive.blk") == "<xml>v1</xml>"


def test_rename_refuses_bad_or_taken_names(client, hub, robot_repo):
    seed(hub)
    client.sync()
    hub.set(serial=HUB2)
    client.post("/robots/assign", {"newRobot": "Mini"})
    head = git(robot_repo, "rev-parse", "HEAD")
    for body, code in (({"from": "Mini", "to": "ftc-test-rc"}, "bad_robot_name"),
                       ({"from": "Mini", "to": "../evil"}, "bad_robot_name"),
                       ({"from": "Nobody", "to": "X"}, "unknown_robot")):
        status, payload = client.post("/robots/rename", body)
        assert status in (400, 404) and payload["code"] == code, payload
    assert git(robot_repo, "rev-parse", "HEAD") == head
    status, payload = client.post("/robots/assign", {"newRobot": "Mini"})  # taken
    assert status == 400 and payload["code"] == "bad_robot_name"
    assert client.post("/robots/assign", {})[0] == 400
    # Renaming to its own name changes nothing.
    assert client.post("/robots/rename", {"from": "Mini", "to": "Mini"})[1]["committed"] is False


def test_restore_refuses_a_backup_of_another_robot(client, hub, robot_repo):
    seed(hub)
    commit = client.sync()[1]["commitHash"]
    hub.set(serial=HUB2)
    client.post("/robots/assign", {"newRobot": "Mini"})
    before = hub.snapshot()
    status, payload = client.post("/restore", {"commitHash": commit, "newName": "R", "robot": "FTC-TEST-RC",
                                               "files": ["blocks/Drive.blk"]})
    assert status == 409 and payload["code"] == "wrong_robot" and payload["robot"] == "Mini", payload
    assert "This is Mini's Control Hub" in payload["error"]
    # Without saying which robot, Mini's files at that commit are all there is: none.
    status, payload = client.post("/restore", {"commitHash": commit, "newName": "R", "files": ["blocks/Drive.blk"]})
    assert status == 400 and "not restorable" in payload["error"]
    assert hub.snapshot() == before


def test_status_says_which_robot_and_a_backup_stops_if_the_hub_changed(client, hub, robot_repo):
    seed(hub)
    client.sync()
    assert client.get("/status")[1]["robot"] == {"name": "FTC-TEST-RC", "known": True}
    hub.set(serial=HUB2)
    client.post("/robots/assign", {"newRobot": "Mini"})
    assert client.get("/status")[1]["robot"] == {"name": "Mini", "known": True}
    hub.set(serial=HUB3)
    assert client.get("/status")[1]["robot"] == {"name": None, "known": False}
    hub.down()
    assert client.get("/status")[1]["robot"] is None
    hub.up()
    # The popup showed FTC-TEST-RC, but the laptop is on Mini's Hub now: nothing is backed up.
    hub.set(serial=HUB2)
    head = git(robot_repo, "rev-parse", "HEAD")
    seed(hub, "meant for the other robot")
    status, payload = client.sync(robot="FTC-TEST-RC")
    assert status == 409 and payload["code"] == "wrong_robot" and payload["robot"] == "Mini", payload
    assert "now on Mini's Hub, not FTC-TEST-RC's" in payload["error"]
    assert git(robot_repo, "rev-parse", "HEAD") == head
    assert client.sync(robot="mini")[0] == 200  # names match without caring about case


# ---- after review ---------------------------------------------------------------------

def test_a_case_only_rename_is_refused():
    reg = rr.Robots()
    dumbo = reg.add("Dumbo", "hub0001")
    with pytest.raises(rr.RobotsError, match="more than capital letters"):
        reg.rename(dumbo, "DUMBO")
    reg.rename(dumbo, "Dumbo 2")
    reg.rename(dumbo, "dumbo")  # by way of another name it works: different folders all along
    assert dumbo.name == "dumbo" and dumbo.former_names == ["Dumbo", "Dumbo 2"]


def test_an_older_backup_is_found_by_name_even_after_its_hub_moved():
    then = rr.Robots.loads(json.dumps({"robots": [{"name": "C", "controlHubs": ["hubX0001"]},
                                                  {"name": "A", "controlHubs": ["hubY0001"]}]}))
    now = rr.Robots.loads(json.dumps({"robots": [{"name": "C", "controlHubs": []},
                                                 {"name": "A", "controlHubs": ["hubY0001", "hubX0001"]}]}))
    assert now.same_robot(then, now.robots[1]).name == "A"
    # By Hub only when the name found isn't another robot's.
    renamed_by_hand = rr.Robots.loads(json.dumps({"robots": [{"name": "Zed", "controlHubs": ["hubY0001"]}]}))
    assert now.same_robot(renamed_by_hand, now.robots[1]).name == "Zed"
    c_by_hub = rr.Robots.loads(json.dumps({"robots": [{"name": "C", "controlHubs": ["hubY0001"]}]}))
    assert now.same_robot(c_by_hub, now.robots[1]) is None


def test_merging_two_laptops_robots():
    ours = rr.Robots.loads(json.dumps({"robots": [{"name": "Dumbo", "controlHubs": ["hub0001"]}]}))
    theirs = rr.Robots.loads(json.dumps({"robots": [
        {"name": "Dumbo", "controlHubs": ["hub0003"], "formerNames": ["Old"]},
        {"name": "Mini", "controlHubs": ["hub0002", "hub0001"]}]}))
    merged = rr.merge(ours, theirs)
    assert [(r.name, r.hubs, r.former_names) for r in merged.robots] == [
        ("Dumbo", ["hub0001", "hub0003"], ["Old"]), ("Mini", ["hub0002"], [])]


def test_rename_refuses_case_only_and_an_existing_folder(client, hub, robot_repo):
    seed(hub)
    client.sync()
    status, payload = client.post("/robots/rename", {"from": "FTC-TEST-RC", "to": "ftc-test-rc"})
    assert status == 400 and "capital letters" in payload["error"]
    (robot_repo / "robots" / "Taken").mkdir()
    (robot_repo / "robots" / "Taken" / "x.txt").write_text("someone's\n")
    status, payload = client.post("/robots/rename", {"from": "FTC-TEST-RC", "to": "Taken"})
    assert status == 409 and payload["code"] == "bad_robot_name"
    assert (robot_repo / ROBOT / "blocks" / "Drive.blk").is_file()


def test_a_failed_rename_puts_everything_back(client, hub, robot_repo):
    seed(hub)
    client.sync()
    head = git(robot_repo, "rev-parse", "HEAD")
    registry = (robot_repo / "robots.json").read_text()
    hook = robot_repo / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\necho no commits today >&2\nexit 1\n")
    hook.chmod(0o755)
    status, payload = client.post("/robots/rename", {"from": "FTC-TEST-RC", "to": "Dumbo"})
    assert status == 500 and payload["code"] == "git_failed", payload
    assert git(robot_repo, "rev-parse", "HEAD") == head
    assert (robot_repo / ROBOT / "blocks" / "Drive.blk").is_file() and not (robot_repo / "robots" / "Dumbo").exists()
    assert (robot_repo / "robots.json").read_text() == registry
    assert git(robot_repo, "status", "--porcelain") == ""


def test_the_first_robot_is_committed_even_with_nothing_on_the_hub(client, hub, robot_repo):
    status, payload = client.sync()  # a new Hub: no programs, no Java
    assert status == 200 and payload["committed"] is True, payload
    assert "robots.json" in git(robot_repo, "ls-files").splitlines()


def test_files_of_a_backup_before_any_robot(client, robot_repo):
    commit = git(robot_repo, "rev-parse", "--short", "HEAD")
    assert client.get(f"/commits/{commit}/files") == (200, {"files": [], "robot": None})


def test_two_laptops_each_add_a_robot_before_pulling(client, hub, robot_repo, tmp_path):
    # The other laptop backed up its own robot first and pushed it.
    import subprocess
    mate = tmp_path / "mate"
    subprocess.run(["git", "clone", "-q", str(tmp_path / "origin.git"), str(mate)], check=True)
    git(mate, "config", "user.name", "Teammate")
    git(mate, "config", "user.email", "mate@example.invalid")
    reg = rr.Robots()
    reg.add("Mini", HUB2)
    (mate / "robots.json").write_text(reg.dumps())
    (mate / "robots" / "Mini" / "blocks").mkdir(parents=True)
    (mate / "robots" / "README.md").write_text(rr.index(reg, {}))
    (mate / "robots" / "Mini" / "blocks" / "Arm.blk").write_text("<xml>arm</xml>")
    git(mate, "add", "-A")
    git(mate, "commit", "-q", "-m", "Mini: first backup")
    git(mate, "push", "-q", "origin", "main")
    # This laptop backs up its robot and pushes: both robots.json changes are kept.
    seed(hub)
    status, payload = client.sync(push=True)
    assert status == 200 and payload["pushed"] is True, payload
    merged = json.loads(git(tmp_path / "origin.git", "show", "main:robots.json"))
    assert [r["name"] for r in merged["robots"]] == ["Mini", "FTC-TEST-RC"]
    listing = git(tmp_path / "origin.git", "show", "main:robots/README.md")
    assert "[Mini](Mini/)" in listing and "[FTC-TEST-RC](FTC-TEST-RC/)" in listing
    assert git(robot_repo, "status", "--porcelain") == ""
