"""Read-only temporal checks for normalized v1.1 exports."""

from collections import defaultdict
from decimal import Decimal, InvalidOperation
from fractions import Fraction

from dms_lab.events import UNOBSERVABLE, expected_event_attr, runs
from dms_lab.report import Issue
from dms_lab.schema import event_defs


class TemporalChecker:
    name = "Temporal"
    rule_ids = ("X_STATE_FLICKER", "X_EVENT_GAP", "X_EVENT_EDGE", "X_UNOBSERVED_EVENT", "X_PTS_DRIFT")

    def run(self, ctx):
        tracks = defaultdict(list)
        for row in ctx.states:
            tracks[row["clip_id"], row["driver_id"]].append(row)
        issues = []
        for rows in tracks.values():
            rows.sort(key=lambda row: int(row["task_frame"]))
            issues.extend(self.check_track(rows, ctx.cfg))
        return issues

    def check_track(self, rows, cfg):
        issues = []

        def flag(rule, field, lo, hi, observed, expected, severity="review"):
            issues.append(Issue(rule, severity, clip_id=rows[lo]["clip_id"],
                                source_frame_start=int(rows[lo]["source_frame"]),
                                source_frame_end=int(rows[hi]["source_frame"]),
                                field=field, observed=observed, expected=expected))

        for field in ("head", "gaze", "eye_left", "eye_right"):
            values = [r.get(field) if r["obs"] == "observed" else None for r in rows]
            for size in (1, 2):
                for i in range(2, len(rows) - size - 1):
                    before, value, after = values[i - 2:i], values[i:i + size], values[i + size:i + size + 2]
                    if len(set(before + after)) != 1 or len(set(value)) != 1 or value[0] == before[0]:
                        continue
                    if any(v is None or v in UNOBSERVABLE for v in before + value):
                        continue
                    if field.startswith("eye"):
                        other = "eye_right" if field == "eye_left" else "eye_left"
                        if any(r.get(other) != before[0] for r in rows[i - 2:i + size + 2]):
                            continue  # skip bilateral blink and changes in the fellow eye
                        if value[0] not in {"open", "half", "closed"} or before[0] not in {"open", "half", "closed"}:
                            continue
                    if int(rows[i + size + 1]["task_frame"]) - int(rows[i - 2]["task_frame"]) == size + 3:
                        flag("X_STATE_FLICKER", field, i, i + size - 1,
                             f"{before[0]} → {value[0]} → {after[0]}", "verify short reversal in pixels")

        numbers = [int(row["task_frame"]) for row in rows]
        for name, spec in event_defs(cfg).items():
            field = spec["attribute"]
            evidence = spec["evidence"]["field"]
            raw = [r.get(field) for r in rows]
            for lo, hi in runs(list(zip(rows, raw)), lambda x: (x[1] in {"true", "false"} and x[0]["obs"] == "observed"
                                          and x[0].get(evidence) in UNOBSERVABLE)
                               or (x[1] == "true" and x[0]["obs"] != "observed")):
                flag("X_UNOBSERVED_EVENT", field, lo, hi, "definite event attribute without observable evidence",
                     "unknown for unobservable state; no event outside the track", "error")

            # Missing task rows prevent an evidence-run comparison. Never bridge those gaps.
            if numbers != list(range(len(rows))):
                continue
            states = [r if r["obs"] == "observed" and r.get(evidence) else None for r in rows]
            expected = expected_event_attr(states, evidence, spec["evidence"]["value"], spec["rule"],
                                           cfg.fps_num, cfg.fps_den)
            gaps = set()
            for lo, hi in runs(list(zip(expected, raw)), lambda x: x == ("true", "false")):
                if lo > 0 and hi + 1 < len(rows) and raw[lo - 1] == raw[hi + 1] == "true":
                    flag("X_EVENT_GAP", name, lo, hi, "false splits continuous qualifying evidence",
                         "verify event continuity on both sides", "error")
                    gaps.update(range(lo, hi + 1))
            shifted = [i not in gaps and want in {"true", "false"} and got in {"true", "false"} and want != got
                       for i, (want, got) in enumerate(zip(expected, raw))]
            for lo, hi in runs(shifted, bool):
                flag("X_EVENT_EDGE", name, lo, hi, "event boundary differs from the state run",
                     "verify inclusive duration and change at end+1", "error")

        step = Fraction(1000 * cfg.fps_den, cfg.fps_num)
        origin = None
        drift = []
        for row in rows:
            try:
                residual = Fraction(Decimal(row["pts_ms"])) - int(row["task_frame"]) * step
            except (KeyError, TypeError, ValueError, OverflowError, InvalidOperation):
                drift.append(False)
                continue
            if origin is None:
                origin = residual
            drift.append(abs(residual - origin) > step / 4)
        for lo, hi in runs(drift, bool):
            flag("X_PTS_DRIFT", "pts_ms", lo, hi, "PTS drift exceeds a quarter frame",
                 "verify frame-map clock alignment", "error")
        return issues


EXTENSION = TemporalChecker()
