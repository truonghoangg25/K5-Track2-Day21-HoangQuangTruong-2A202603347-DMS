"""Derive suggested event keyframes from human-confirmed normalized G03 states."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path

from dms_lab.config import load_config
from dms_lab.events import event_rows_from_attr, expected_event_attr
from dms_lab.schema import aggregate_eye, event_defs


def boundary_rows(states, cfg):
    groups = defaultdict(list)
    for row in states:
        if row["clip_id"] not in {"g03-c1", "g03-c2", "g03-c3"} or row["driver_id"] != "drv-g03":
            raise ValueError("this tool requires confirmed main G03 driver states")
        groups[row["clip_id"]].append(row)
    if not groups:
        raise ValueError("no confirmed states")
    for clip, rows in sorted(groups.items()):
        rows.sort(key=lambda row: int(row["task_frame"]))
        if [int(row["task_frame"]) for row in rows] != list(range(480)):
            raise ValueError(f"{clip}: need all 480 task frames, including explicit outside rows")
        if any(r["obs"] not in {"observed", "outside"} for r in rows):
            raise ValueError(f"{clip}: resolve missing/deleted/no_track frame mapping first")
        observed = [r if r["obs"] == "observed" else None for r in rows]
        for r in filter(None, observed):
            expected, reason = aggregate_eye(r["eye_left"], r["eye_right"])
            if r["eye"] != expected or (reason and r["review_reason"] != reason):
                raise ValueError(f"{clip} frame {r['task_frame']}: eye aggregate or asymmetric reason inconsistent")
        for name, spec in event_defs(cfg).items():
            key, evidence = spec["attribute"], spec["evidence"]
            if any(r is not None and r.get(evidence["field"]) not in cfg.taxonomy["state_fields"][evidence["field"]]
                   for r in observed):
                raise ValueError(f"{clip}: invalid confirmed evidence for {name}")
            values = expected_event_attr(observed, evidence["field"], evidence["value"], spec["rule"],
                                         cfg.fps_num, cfg.fps_den)
            intervals = event_rows_from_attr(values, clip_id=clip, driver_id="drv-g03", event=name,
                                             rule=spec["rule"], fps_num=cfg.fps_num, fps_den=cfg.fps_den)
            by_frame = {i: e.status for e in intervals for i in range(e.start, e.end + 1)}
            previous = None
            for frame, value in enumerate(values):
                if value is not None and value != previous:
                    status = by_frame.get(frame, "")
                    yield dict(clip_id=clip, frame=frame, attribute=key, value=value,
                               event_status=status, review_reason="partial_event" if status == "pending" else "")
                previous = value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--states", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--confirmed", required=True, action="store_true", help="attest states have been verified by annotator")
    args = parser.parse_args()
    with args.states.open(encoding="utf-8", newline="") as f:
        rows = list(boundary_rows(csv.DictReader(f), load_config()))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["clip_id", "frame", "attribute", "value", "event_status", "review_reason"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} event boundary suggestions for annotator review")


if __name__ == "__main__":
    main()
