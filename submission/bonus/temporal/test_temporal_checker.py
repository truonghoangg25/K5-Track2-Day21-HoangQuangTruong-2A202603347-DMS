from copy import deepcopy
from dataclasses import asdict
from pathlib import Path

import pytest

from dms_lab.config import load_config
from dms_lab.events import event_rows_from_attr, expected_event_attr
from dms_lab.schema import event_defs
from dms_lab.student_extensions.protocol import ExtensionContext
from submission.bonus.temporal.checker import EXTENSION


def state_context():
    cfg = load_config()
    return ExtensionContext(Path("."), cfg, [
        dict(clip_id="experiment", driver_id="test-driver", task_frame=str(i), source_frame=str(i),
             pts_ms=f"{1000 * i / 30:.3f}", obs="observed", visible_track="1",
             eye_left="open", eye_right="open", eye="open", mouth="closed", head="front",
             gaze="road", review_reason="none", can_review="false",
             eyes_closed_event="false", yawn_event="false", phone_event="false")
        for i in range(90)
    ], [], [], [])


def fill(ctx, lo, hi, **values):
    for row in ctx.states[lo:hi + 1]:
        row.update(values)


def eye(ctx, lo, hi):
    fill(ctx, lo, hi, eye_left="closed", eye_right="closed", eye="closed")


def events(ctx, derive):
    events = []
    for name, spec in event_defs(ctx.cfg).items():
        field = spec["attribute"]
        states = [r if r["obs"] == "observed" else None for r in ctx.states]
        if derive:
            out = expected_event_attr(states, spec["evidence"]["field"], spec["evidence"]["value"], spec["rule"], 30, 1)
            for row, value in zip(ctx.states, out):
                row[field] = value or "unknown"
        values = [r[field] if r else None for r in states]
        events.extend(asdict(r) for r in event_rows_from_attr(
            values, clip_id="experiment", driver_id="test-driver", event=name, rule=spec["rule"], fps_num=30, fps_den=1))
    ctx.events = events


def case(name):
    ctx = state_context()
    if name == "blink":
        eye(ctx, 20, 21)
    elif name == "short_mouth":
        fill(ctx, 20, 21, mouth="other_open")
    elif name in {"head_flicker", "real_short_glance"}:
        fill(ctx, 20, 21, head="left")  # identical traces, different assumed cause
    elif name == "slow_state_error":
        fill(ctx, 20, 23, head="left")
    elif name in {"unknown_gap", "outside_gap", "broken_event", "early_end", "stale_unknown", "stale_outside"}:
        eye(ctx, 10, 60)
        if name in {"unknown_gap", "stale_unknown"}:
            fill(ctx, 30, 30, eye="unknown", eye_left="unknown", eye_right="unknown", review_reason="other", can_review="true")
        if name in {"outside_gap", "stale_outside"}:
            fill(ctx, 30, 30, obs="outside", visible_track="0", eye="unknown", eye_left="unknown", eye_right="unknown")
    elif name == "partial_start":
        eye(ctx, 0, 7)
        fill(ctx, 0, 7, review_reason="partial_event", can_review="true")
    elif name == "partial_end":
        eye(ctx, 85, 89)
        fill(ctx, 85, 89, review_reason="partial_event", can_review="true")
    elif name == "negative_control":
        fill(ctx, 10, 50, head="down", gaze="other")
    elif name == "clock_drift":
        for i in range(20, 90):
            ctx.states[i]["pts_ms"] = f"{1000 * i / 30 + 10:.3f}"
    events(ctx, derive=True)
    if name == "broken_event":
        fill(ctx, 30, 31, eyes_closed_event="false")
    if name == "early_end":
        fill(ctx, 58, 60, eyes_closed_event="false")
    if name in {"stale_unknown", "stale_outside"}:
        fill(ctx, 30, 30, eyes_closed_event="true")
    events(ctx, derive=False)
    return ctx


CASES = {
    "blink": (False, set()), "short_mouth": (False, set()),
    "head_flicker": (True, {"X_STATE_FLICKER"}), "real_short_glance": (False, {"X_STATE_FLICKER"}),
    "slow_state_error": (True, set()), "unknown_gap": (False, set()), "outside_gap": (False, set()),
    "broken_event": (True, {"X_EVENT_GAP"}), "early_end": (True, {"X_EVENT_EDGE"}),
    "stale_unknown": (True, {"X_UNOBSERVED_EVENT"}), "stale_outside": (True, {"X_UNOBSERVED_EVENT"}),
    "partial_start": (False, set()), "partial_end": (False, set()),
    "negative_control": (False, set()), "clock_drift": (True, {"X_PTS_DRIFT"}),
}


@pytest.mark.parametrize("name", CASES)
def test_temporal(name):
    ctx = case(name)
    original = deepcopy(ctx.states)
    assert {i.rule_id for i in EXTENSION.run(ctx)} == CASES[name][1]
    assert ctx.states == original


@pytest.mark.parametrize("event,short,long,field,value", [
    ("eyes_closed", 15, 16, "eye", "closed"), ("yawn", 29, 30, "mouth", "yawn"),
    ("phone", 29, 30, "gaze", "phone"),
])
def test_inclusive_threshold(event, short, long, field, value):
    attrs = event_defs(load_config())[event]["attribute"]
    for n, expected in ((short, "false"), (long, "true")):
        ctx = state_context()
        fill(ctx, 10, 10 + n - 1, **{field: value})
        events(ctx, derive=True)
        assert ctx.states[9][attrs] == "false"
        assert [row[attrs] for row in ctx.states[10:10+n]] == [expected] * n
        assert ctx.states[10 + n][attrs] == "false"
        assert not EXTENSION.run(ctx)


def test_different_events_may_overlap():
    ctx = state_context()
    eye(ctx, 12, 34)
    fill(ctx, 10, 45, gaze="phone", mouth="yawn")
    events(ctx, derive=True)
    assert {x["event"] for x in ctx.events} == {"eyes_closed", "phone", "yawn"}
    assert not EXTENSION.run(ctx)


@pytest.mark.parametrize("name", ("partial_start", "partial_end"))
def test_short_boundary_events_are_pending(name):
    ctx = case(name)
    assert len(ctx.events) == 1
    assert ctx.events[0]["status"] == "pending"
