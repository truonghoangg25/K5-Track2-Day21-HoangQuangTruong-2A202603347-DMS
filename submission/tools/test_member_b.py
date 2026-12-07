import pytest

from submission.tools.member_b import check_timer
from submission.tools.qc_support import expected


def session(start, pause, resume, finish):
    times = [f"2026-01-01T00:00:{s:02d}.000Z" for s in (start, pause, resume, finish)]
    return {"active_ms": 1000 * (pause-start + finish-resume), "events": [
        {"action": action, "at_utc": ts} for action, ts in zip(("start", "pause", "resume", "finish"), times)
    ]}


def log():
    return {"schema": 1, "group": "G03", "member": "B", "clip": "g03-c1-r2", "mode": "manual",
            "stages": {"state": session(1, 5, 8, 12), "landmark": session(13, 17, 18, 24)},
            "active_total_ms": 18000}


def test_timer_excludes_paused_intervals():
    assert check_timer(log()) == {"state": 8000, "landmark": 10000}


def test_timer_rejects_overlapping_timing():
    data = log()
    data["stages"]["landmark"] = session(9, 13, 18, 24)
    with pytest.raises(ValueError, match="overlap"):
        check_timer(data)


def test_timer_rejects_incomplete_or_edited_totals():
    data = log()
    data["stages"]["state"]["events"].pop()
    with pytest.raises(ValueError, match="incomplete"):
        check_timer(data)


def test_member_b_main_scope_rejects_replica_mix():
    with pytest.raises(ValueError, match="main only"):
        expected(None, True, clip="g03-c2")
