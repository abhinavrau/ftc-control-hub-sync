# Real-Hub recordings

`scripts/hub_smoke.py` writes one JSON file per adb command here during a
real-Hub session (exit code, stdout and stderr), plus `layout.txt` with the
Hub's `/sdcard/FIRST` listing. Commit them. `tests/test_recordings.py` replays
each command against the fake adb and fails if the fake no longer matches.

First recorded on 2026-12-16 from a real Control Hub. Rerun the session after
an adb or Hub OS update to refresh them.
