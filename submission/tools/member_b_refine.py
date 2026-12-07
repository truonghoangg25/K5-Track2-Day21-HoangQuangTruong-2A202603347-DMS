"""Correct c2 profile eye labels against visible pixel contours after freezing BEFORE."""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

import cv2
import numpy as np

from dms_lab.cvat_api import CvatClient, load_credentials
from dms_lab.cvat_build import LabelIndex, symbolize_payload
from dms_lab.events import runs
from submission.tools.cvat_verify import local_host
from submission.tools.member_b_ai import MEDIA, WORK, frames, require, save, specification
from submission.tools.member_b_export import HANDOVER
from submission.tools.prelabel_g03 import PATCHES, envelope, face_box, feature, patch

EYES = ("mattrai", "matphai")
STATE = "day21-g03-state-g03-c2"
LANDMARK = "day21-g03-landmark-g03-c2"
REVIEW = WORK / "c2-profile-review.json"


def profile_eyes(gray, box):
    tile, ox, oy = patch(box, (0, .13, 1, .52), gray)
    _, _, stats, centres = cv2.connectedComponentsWithStats((tile >= 202).astype(np.uint8))
    whites = [centre for stat, centre in zip(stats[1:], centres[1:]) if 35 <= stat[4] <= 120]
    if len(whites) != 2:
        return None
    whites.sort(key=lambda xy: xy[0])
    dark = (tile < float(np.median(tile)) - 38).astype(np.uint8)
    contours, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    result = []
    for centre in whites:
        candidates = []
        for contour in contours:
            _, _, width, height = cv2.boundingRect(contour)
            if 25 <= width <= 50 and 14 <= height <= 29 and cv2.pointPolygonTest(contour, tuple(centre), False) > 0:
                candidates.append((contour, height))
        if len(candidates) != 1:
            return None
        contour, height = candidates[0]
        outline = envelope(cv2.drawContours(np.zeros_like(dark), [contour], -1, 1, cv2.FILLED), 5, True)
        if outline is None:
            return None
        result.append((height, [[int(x + ox), int(y + oy)] for x, y in outline]))
    return result


def plan(state, landmarks, idx_state, idx_landmark, image_names):
    track = copy.deepcopy(state["tracks"][0])
    by_frame = {r["frame"]: r for r in track["shapes"]}
    fields = ("eye_left", "eye_right", "eye", "eyes_closed_event")
    ids = {idx_state.attr_id("face_state", k): v
           for k, v in zip(fields, ("open", "open", "open", "false"))}
    head_id = idx_state.attr_id("face_state", "head")
    left_id = idx_state.attr_id("face_state", "eye_left")
    aggregate_id = idx_state.attr_id("face_state", "eye")
    changed, heights, calibration = [], [], {"open": [], "closed": []}
    for i, image in enumerate(frames(MEDIA / "g03-c2.mp4")):
        row = by_frame.get(i)
        if row is None or row["outside"]:
            continue
        old = {a["spec_id"]: a["value"] for a in row["attributes"]}
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        x1, y1, x2, y2 = map(round, row["points"])
        box = x1, y1, x2 - x1, y2 - y1
        if old[head_id] == "front" and i in range(0, 480, 16):
            for key in EYES:
                tile, _, _ = patch(box, PATCHES[key], gray)
                reading = feature(tile, box[2], key)
                if reading and old[left_id] == "open":
                    calibration["open"].append(reading[2])
        if old[head_id] == "front" and old[left_id] == "closed":
            for key in EYES:
                tile, _, _ = patch(box, PATCHES[key], gray)
                reading = feature(tile, box[2], key)
                if reading:
                    calibration["closed"].append(reading[2])
        if old[head_id] not in ("left", "right") or old[aggregate_id] != "unknown":
            continue
        found = profile_eyes(gray, box)
        if found is None:
            continue
        heights.extend(eye[0] for eye in found)
        changed.append(i)
        for attr in row["attributes"]:
            if attr["spec_id"] in ids:
                attr["value"] = ids[attr["spec_id"]]
    require(calibration["open"] and calibration["closed"] and heights, "missing pixel calibration")
    open_ref = float(np.median(calibration["open"]))
    closed_ref = float(np.median(calibration["closed"]))
    require(12 <= open_ref - closed_ref <= 22 and min(heights) > closed_ref + .8 * (open_ref - closed_ref),
            "profile apertures are not confidently open")

    target = next((i for i, name in enumerate(image_names) if name.endswith("f00261.png")), None)
    require(target is not None, "missing c2 profile anchor")
    gray = cv2.imread(str(MEDIA / "anchors" / image_names[target]), cv2.IMREAD_GRAYSCALE)
    box = face_box(None, gray, True, None)
    require(box is not None, "missing profile anchor face box")
    found = profile_eyes(gray, box)
    require(found is not None, "profile anchor eyes are not supported by pixel contours")
    outline_by_label = {idx_landmark.label_id(eye): (eye, contour) for eye, (_, contour) in zip(EYES, found)}
    refined, movements = [], []
    for shape in landmarks["shapes"]:
        if shape["frame"] != target or shape["label_id"] not in outline_by_label:
            continue
        new = copy.deepcopy(shape)
        eye, outline = outline_by_label[new["label_id"]]
        start = 14 if eye == EYES[0] else 22
        replacements = {idx_landmark.sub_id(eye, f"p{pid}"): point for pid, point in enumerate(outline, start)}
        require(len(new["elements"]) == 8, "profile anchor eye sublabel count changed")
        for node in new["elements"]:
            point = replacements[node["label_id"]]
            movements.append(float(np.linalg.norm(np.asarray(node["points"]) - point)))
            node["points"] = point
        refined.append(new)
    require(len(refined) == 2 and max(movements) > 5, "no demonstrated profile landmark correction")
    intervals = runs(range(480), set(changed).__contains__)
    evidence = {
        "event": "c2 profile eye review", "face_pose": "horizontal rotation",
        "state_frames_corrected": len(changed), "intervals": intervals,
        "closed_ref_px": closed_ref, "open_ref_px": open_ref,
        "observed_profile_height_px": [min(heights), max(heights)],
        "anchor": image_names[target], "landmarks_corrected": len(movements),
        "largest_pre_correction_offset_px": round(max(movements), 2),
    }
    return track, refined, evidence


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    require((HANDOVER / "before").is_dir(), "freeze BEFORE first")
    require(not args.apply or not (HANDOVER / "after").exists(), "AFTER is frozen")
    host, tasks = specification()
    require(host == local_host(load_credentials()["CVAT_HOST"]), "CVAT host changed")
    client = CvatClient(host=host)
    before, live, indices = {}, {}, {}
    for name in (STATE, LANDMARK):
        tid = tasks[name]["task_id"]
        task = client.task(tid)
        require(task["name"] == name and task["size"] == tasks[name]["size"], "live task identity changed")
        prior = json.loads((WORK / f"{name}-readback.json").read_text())
        before[name] = prior
        live[name] = client.get_annotations("tasks", tid)
        indices[name] = LabelIndex(client.task_labels(tid))
    require([r["name"] for r in client.task_meta(tasks[LANDMARK]["task_id"])["frames"]] == tasks[LANDMARK]["frame_names"],
            "c2 anchor order changed")
    track, edited, evidence = plan(before[STATE], before[LANDMARK], indices[STATE], indices[LANDMARK],
                                    tasks[LANDMARK]["frame_names"])
    plan_by_task = ((STATE, "tracks", [track]), (LANDMARK, "shapes", edited))
    pending = []
    for name, field, new_objects in plan_by_task:
        old = before[name]
        update = {obj["id"]: obj for obj in new_objects}
        expected = {**old, field: [update.get(obj["id"], obj) for obj in old[field]]}
        wanted = symbolize_payload(expected, indices[name])
        current = live[name]
        complete = not current["tags"] and symbolize_payload(current, indices[name]) == wanted
        require(current == old or complete, f"{name}: unexpected changes since BEFORE")
        pending.append((name, field, new_objects, current, wanted, complete))
    print(json.dumps(evidence), flush=True)
    if not args.apply:
        save(REVIEW, evidence)
        return
    require((HANDOVER / "qc" / "review_log.csv").is_file(), "record the review decisions before applying")
    require(json.loads(REVIEW.read_text()) == json.loads(json.dumps(evidence)), "perform dry-run on current payload")
    for name, field, new_objects, current, wanted, complete in pending:
        tid = tasks[name]["task_id"]
        require(client.get_annotations("tasks", tid) == current, f"{name}: annotations changed during review")
        if not complete:
            client._req("PATCH", f"/api/tasks/{tid}/annotations", params={"action": "update"},
                        json={"version": current["version"], "tags": [], "shapes": [], "tracks": [], field: new_objects},
                        retries=0)
        actual = client.get_annotations("tasks", tid)
        require(not actual["tags"] and symbolize_payload(actual, indices[name]) == wanted,
                f"{name}: refinement readback differs")
        save(WORK / f"{name}-refined-readback.json", actual)
        print(f"{name}: correction readback verified", flush=True)


if __name__ == "__main__":
    main()
