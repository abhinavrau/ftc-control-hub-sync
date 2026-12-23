"""Layer 1: pure functions, no processes."""
from datetime import datetime
from pathlib import Path

import pytest

import local_helper as lh

GOLDEN = Path(__file__).resolve().parent / "golden" / "rename"


# ---- prefix -----------------------------------------------------------------

@pytest.mark.parametrize("name,prefix", [
    ("Restored", "Restored"),
    ("Restored_", "Restored"),
    ("Restored__", "Restored"),
    ("Restored_a1c2d3e", "Restored_a1c2d3e"),
    ("Q1", "Q1"),
    ("A" * 30, "A" * 30),
])
def test_prefix_valid(name, prefix):
    assert lh.validate_prefix(name) == prefix


@pytest.mark.parametrize("name", [
    "1Restored", "_Restored", "Re stored", "Re-stored", "Restoréd", "A" * 31,
    "../evil", None, 5,
])
def test_prefix_rejected_not_stripped(name):
    with pytest.raises(lh.HelperError) as e:
        lh.validate_prefix(name)
    assert e.value.status == 400 and e.value.code == "bad_request"


def test_prefix_joining_uses_single_underscore():
    for raw in ("Restored", "Restored_"):
        assert lh.joined_name(lh.validate_prefix(raw), "AutoBlue.java") == "Restored_AutoBlue.java"


# ---- commit hash ------------------------------------------------------------

@pytest.mark.parametrize("h", ["a1c2", "a1c2d3e", "0" * 40])
def test_hash_valid(h):
    assert lh.validate_hash(h) == h


@pytest.mark.parametrize("h", ["abc", "A1C2D3E", "0" * 41, "--output=x", "HEAD", "a1c2 d3", "", None])
def test_hash_rejected(h):
    with pytest.raises(lh.HelperError) as e:
        lh.validate_hash(h)
    assert e.value.status == 404 and e.value.code == "unknown_commit"


# ---- note and status ----------------------------------------------------------

def test_note_trimmed():
    assert lh.validate_note("  Tuned lift  ") == "Tuned lift"


@pytest.mark.parametrize("note", ["", "   ", "two\nlines", "cr\rline", "x" * 201, None, 3])
def test_note_rejected(note):
    with pytest.raises(lh.HelperError) as e:
        lh.validate_note(note)
    assert e.value.code == "bad_request"


def test_note_max_length_ok():
    assert lh.validate_note("x" * 200) == "x" * 200


@pytest.mark.parametrize("status", lh.STATUSES)
def test_status_valid(status):
    assert lh.validate_status(status) == status


@pytest.mark.parametrize("status", ["[tested on bot]", "Tested on bot", "tested", "", None])
def test_status_rejected(status):
    with pytest.raises(lh.HelperError) as e:
        lh.validate_status(status)
    assert e.value.code == "bad_request"


# ---- timestamps and backups ---------------------------------------------------

def test_timestamp_format_local_no_colons():
    assert lh.make_timestamp(datetime(2025, 1, 20, 14, 30, 22)) == "2025-01-20T14-30-22"


def test_timestamp_uses_local_time():
    before = datetime.now().replace(microsecond=0)
    ts = lh.make_timestamp()
    after = datetime.now()
    assert lh.TS_DIR_RE.match(ts) and ":" not in ts
    assert before <= datetime.strptime(ts, lh.TS_FORMAT) <= after


def test_unique_backup_dir_suffix(tmp_path):
    ts = "2025-01-20T14-30-22"
    assert lh.unique_backup_dir(tmp_path, ts).name == ts
    (tmp_path / ts).mkdir()
    assert lh.unique_backup_dir(tmp_path, ts).name == ts + "-2"
    (tmp_path / (ts + "-2")).mkdir()
    assert lh.unique_backup_dir(tmp_path, ts).name == ts + "-3"


def test_unique_backup_dir_never_reuses_pruned_name(tmp_path):
    ts = "2025-01-20T14-30-22"
    (tmp_path / (ts + "-5")).mkdir()  # ts .. ts-4 were pruned already
    assert lh.unique_backup_dir(tmp_path, ts).name == ts + "-6"


def test_prune_keeps_newest_and_orders_suffixes():
    names = [
        "2025-01-20T14-30-22-10", "2025-01-20T14-30-22", "2025-01-21T09-00-00",
        "2025-01-20T14-30-22-2", "2024-12-31T23-59-59", "notes", "README",
    ]
    assert lh.backups_to_prune(names, 2) == [
        "2024-12-31T23-59-59", "2025-01-20T14-30-22", "2025-01-20T14-30-22-2",
    ]
    assert lh.backups_to_prune(names, 20) == []


# ---- error body ---------------------------------------------------------------

def test_error_body_shape():
    e = lh.HelperError(409, "name_collision", "clash", collisions=["A.blk"])
    assert e.body() == {"success": False, "error": "clash", "code": "name_collision", "collisions": ["A.blk"]}


# ---- Java renamer (golden files) ------------------------------------------------

CASES = sorted(p.name for p in GOLDEN.iterdir() if p.is_dir())


@pytest.mark.parametrize("case", CASES)
def test_java_renamer_golden(case):
    src_dir, out_dir = GOLDEN / case / "in", GOLDEN / case / "out"
    sources = {p.relative_to(src_dir).as_posix(): p.read_text(encoding="utf-8")
               for p in sorted(src_dir.rglob("*.java"))}
    result = lh.rename_java_sources(sources, "Restored_a1c2d3e")
    for rel, text in result.items():
        expected = (out_dir / rel).read_text(encoding="utf-8")
        assert text == expected, f"{case}/{rel}"


def test_renamer_ignores_identifier_substrings():
    out = lh.rename_java_sources({"a/Lift.java": "Lift x; LiftMotor y; MyLift z; Lift$1 w; Lift.tick();"}, "P")
    assert out["a/Lift.java"] == "P_Lift x; LiftMotor y; MyLift z; Lift$1 w; P_Lift.tick();"


def test_renamer_keeps_crlf():
    text = "public class A {\r\n  A() {}\r\n}\r\n"
    assert lh.rename_java_sources({"A.java": text}, "P")["A.java"] == "public class P_A {\r\n  P_A() {}\r\n}\r\n"


# ---- what sync commits --------------------------------------------------------

@pytest.mark.parametrize("rel,keep", [
    ("blocks/Auto.blk", True),
    ("blocks/Auto.js", True),
    ("blocks/AUTO; MECANUM DRIVE .blk", True),
    ("blocks/clipboard.xml", False),
    ("blocks/projectslock/x", False),
    ("blocks/sub/Auto.blk", False),
    ("java/src/org/firstinspires/ftc/teamcode/Auto.java", True),
    ("java/src/org/firstinspires/ftc/teamcode/notes.txt", True),
    ("java/src/10fbed1b.mtpmgr.tmp", False),
    ("java/src/jars/ce19.mtpmgr.tmp", False),
    ("java/build/out.dex", False),
    ("java/srcBackups/OnBot-build-1.zip", False),
    ("java/lib/x.jar", False),
    ("README.md", False),
])
def test_keep_in_repo(rel, keep):
    assert lh.keep_in_repo(rel) is keep


def test_empty_prefix_keeps_names():
    assert lh.validate_prefix("") == ""
    assert lh.joined_name("", "AutoBlue.java") == "AutoBlue.java"
    assert lh.joined_name("R1", "AutoBlue.java") == "R1_AutoBlue.java"


@pytest.mark.parametrize("value,ok", [
    (None, None),
    ([], []),
    (["LogGamepad"], ["LogGamepad"]),
    (["AUTO; MECANUM DRIVE ", "(mec) driveFunctions test"], ["AUTO; MECANUM DRIVE ", "(mec) driveFunctions test"]),
    (["A", "A"], ["A"]),
])
def test_blocks_programs_valid(value, ok):
    assert lh.validate_blocks_programs(value) == ok


@pytest.mark.parametrize("value", [
    "LogGamepad", [""], ["../x"], ["a/b"], [".."], ["x" * 101], [3], ["ok"] * 21, ["tab\there"],
])
def test_blocks_programs_rejected(value):
    with pytest.raises(lh.HelperError):
        lh.validate_blocks_programs(value)


def test_git_blob_ids_match_git():
    import subprocess
    data = b"line one\r\nline two\n"
    real = subprocess.run(["git", "hash-object", "--stdin", "--no-filters"], input=data,
                          capture_output=True, check=True).stdout.decode().strip()
    lf = subprocess.run(["git", "hash-object", "--stdin", "--no-filters"], input=data.replace(b"\r\n", b"\n"),
                        capture_output=True, check=True).stdout.decode().strip()
    assert lh.git_blob_ids(data) == {real, lf}


def test_a_popup_closed_before_the_answer_is_quiet():
    """Closing the popup mid-request must not print a traceback or log a fake error."""
    logged, sent = [], []

    class FakeHandler:
        server = type("S", (), {"helper": type("H", (), {"log": staticmethod(logged.append)})()})()

        def _send(self, status, body):
            sent.append(status)
            raise BrokenPipeError(32, "Broken pipe")

    lh.Handler._dispatch(FakeHandler(), lambda: {"ok": True})
    assert sent == [200] and logged == []
    # A real error is still logged, and its answer tried once.
    sent.clear()
    lh.Handler._dispatch(FakeHandler(), lambda: 1 / 0)
    assert sent == [500] and logged == ["Unexpected error: ZeroDivisionError('division by zero')"]
