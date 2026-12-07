"""Build, check and optionally import the four local G03 Member B annotations."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

from dms_lab.config import load_config
from dms_lab.cvat_api import CvatClient, load_credentials
from dms_lab.cvat_build import (
    LabelIndex, SymbolicIndex, build_landmark_shapes, build_state_track, canonical,
    frame_attr_values, resolve_payload, symbolize_payload,
)
from dms_lab.cvat_labels import skeleton_labels, state_labels
from dms_lab.events import event_rows_from_attr, runs
from dms_lab.schema import aggregate_eye, event_defs
from dms_lab.truth import FrameTruth
from submission.bonus.e_ai_assist.prelabel_landmarks import detect, face_centres, to_truth
from submission.tools.cvat_verify import label_schema, local_host
from submission.tools.prelabel_g03 import analyze

WORK = Path("work/member-b-ai")
MEDIA = Path("data/prepared")
TASKS = Path("work/member-b/verified/tasks.json")
CLIPS = ("g03-c1", "g03-c2")
NAMES = tuple(f"day21-g03-{kind}-{clip}{suffix}"
              for clip, suffix in zip(CLIPS, ("-r2", ""))
              for kind in ("state", "landmark"))


def require(ok, description):
    if not ok:
        raise ValueError(description)


def save(path, data):
    path.write_text(json.dumps(data, sort_keys=True, indent=1) + "\n", encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def specification():
    meta = json.loads(TASKS.read_text(encoding="utf-8"))
    by_name = {row["name"]: row for row in meta["tasks"]}
    require(set(by_name) == set(NAMES) and len(meta["tasks"]) == 4, "incorrect Member B task scope")
    require(len({x["task_id"] for x in by_name.values()}) == 4, "duplicate task ID")
    return local_host(meta["host"]), by_name


def frames(path):
    cap = cv2.VideoCapture(str(path))
    try:
        while True:
            ok, image = cap.read()
            if not ok:
                break
            yield image
    finally:
        cap.release()


def phone_in_hand(image):
    # The left cabin region shows the dark phone rim, bright flat display and hand below.
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return (np.mean(gray[365:395, 127:150]) > 120
            and np.mean(gray[342:349, 123:153]) < 55
            and np.mean(gray[415:432, 123:153]) > 152)


def state_truths(clip, cfg):
    grayscale = clip == "g03-c2"
    rows = []
    previous = None
    for image in frames(MEDIA / f"{clip}.mp4"):
        box, evidence, _, _ = analyze(image, grayscale, previous, cfg)
        rows.append((box, evidence, grayscale and phone_in_hand(image)))
        previous = box
    require(len(rows) == 480, f"{clip} must have 480 decoded frames")

    # Per-clip aperture endpoints come from the distinct closed and open contour modes.
    eye_parts = ("mattrai", "matphai")
    endpoints = {}
    for part in eye_parts:
        samples = [e[part]["aperture"] for _, e, _ in rows if part in e and not e[part]["possible_occlusion"]]
        modes = Counter(samples)
        floor, ceiling = min(samples), modes.most_common(1)[0][0]
        require(0.25 <= ceiling - floor <= 0.45, f"{clip} aperture span is uncalibrated")
        endpoints[part] = floor, ceiling

    # Sustained high opening bracketed by a return to a closed mouth, and
    # shorter cyclic articulation in the moderate-opening band.
    apertures = [e.get("mouth_aperture") for _, e, _ in rows]
    vowels = set()
    sustained = set()
    for lo, hi in runs(apertures, lambda value: value is not None and value > .32):
        band = apertures[lo:hi + 1]
        bracketed = lo > 0 and hi + 1 < len(rows) and (apertures[lo - 1] or 1.0) <= .25 and (apertures[hi + 1] or 1.0) <= .25
        if bracketed and len(band) >= 20 and min(band) > .70:
            sustained.update(range(lo, hi + 1))
        elif len(band) >= 8 and max(band) < .65 and sum(
                band[i - 1] < band[i] >= band[i + 1] for i in range(1, len(band) - 1)) >= 2:
            vowels.update(range(lo, hi + 1))

    truths = []
    for i, (box, e, phone) in enumerate(rows):
        if box is None:
            truths.append(FrameTruth(i, False, None))
            continue
        yaw, pitch = e.get("nose_tip_offset"), e.get("nose_tip_height")
        if yaw is None or pitch is None:
            head = "unknown"
        elif yaw < -.075:
            head = "left"
        elif yaw > .075:
            head = "right"
        elif grayscale and pitch > .555:
            head = "down"
        else:
            head = "front"

        eyes = []
        offsets = []
        for part in eye_parts:
            ev = e.get(part)
            if not ev or ev["possible_occlusion"]:
                eyes.append("unknown")
                continue
            floor, ceiling = endpoints[part]
            coverage = 1 - (ev["aperture"] - floor) / (ceiling - floor)
            eyes.append("closed" if coverage >= .8 else "half" if coverage >= .2 else "open")
            offsets.append(ev.get("pupil_offset"))
        eye, asymmetric = aggregate_eye(*eyes)
        reason = asymmetric or "none"
        gaze = "unknown"
        if offsets and all(offset is not None for offset in offsets):
            if head == "down":
                if phone and all(offset < -.04 for offset in offsets):
                    gaze = "phone"
                elif not phone:
                    gaze = "other"
            elif head == "front" and all(abs(offset) <= .03 for offset in offsets):
                gaze = "road"

        ratio = apertures[i]
        if e["possible_lower_occlusion"]:
            mouth = "occluded"
        elif i in sustained:
            mouth = "yawn"
        elif i in vowels:
            mouth = "talk"
        elif ratio is None:
            mouth = "unknown"
        elif ratio <= .255 or (grayscale and head in ("left", "right") and ratio < .32):
            mouth = "closed"
        else:
            mouth = "other_open"
        if reason == "none":
            if e["possible_lower_occlusion"]:
                reason = "occlusion"
            elif mouth == "unknown":
                reason = "ambiguous_action"
            elif gaze == "unknown" or head == "unknown" or eye == "unknown":
                reason = "ambiguous_target"
        x, y, w, h = box
        states = dict(eye_left=eyes[0], eye_right=eyes[1], eye=eye, mouth=mouth, head=head, gaze=gaze,
                      review_reason=reason, can_review=str(reason != "none").lower())
        truths.append(FrameTruth(i, True, states, box=(x, y, x + w, y + h)))
    attrs = frame_attr_values(truths, cfg)
    for event, definition in event_defs(cfg).items():
        values = [row[definition["attribute"]] if row is not None else None for row in attrs]
        for row in event_rows_from_attr(values, clip_id=clip, driver_id="drv-g03", event=event,
                                        rule=definition["rule"], fps_num=cfg.fps_num, fps_den=cfg.fps_den):
            if row.status == "pending":
                for truth in truths[row.start:row.end + 1]:
                    if truth.states["review_reason"] in ("none", "ambiguous_target"):
                        truth.states.update(review_reason="partial_event", can_review="true")
    return truths, endpoints


def matching_seam(outline):
    """Use the measured meeting line of closed lips for the inner lip outlines."""
    upper = np.asarray(outline[:7])
    lower = np.asarray([outline[0], *reversed(outline[7:]), outline[6]])
    middle = (upper + lower) / 2
    places = np.linspace(1, 5, 5)
    seam = [(float(np.interp(index, range(7), middle[:, 0])),
             float(np.interp(index, range(7), middle[:, 1]))) for index in places]
    return [*seam, *reversed(seam[1:-1])]


def landmark_truth(name, cfg, model, centres):
    path = MEDIA / "anchors" / name
    image = cv2.imread(str(path))
    require(image is not None, f"unable to read {name}")
    width, height = image.shape[1], image.shape[0]
    grayscale = name.startswith("g03-c2")
    real = name.endswith(".jpg")
    model_points = None
    detected = 0
    if grayscale:
        target = centres.get(name)
        require(not real or target is not None, "LaPa target absent from G03 package")
        mesh, _, detected = detect(model, path, target)
        if mesh is not None:
            if real:
                require(np.linalg.norm(mesh.mean(axis=0) - target) <= .23 * float(np.ptp(mesh[:, 0])),
                        "LaPa detection too far from designated target")
            model_points = to_truth(mesh, (width, height))

    if real:
        require(model_points is not None, "LaPa target was not detected")
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)[:, :, 0]
        # Both projected eyelid contours lie in two dark lenses, and brightness
        # recovers sharply at the brow and nose tip. Retain estimated eye points.
        sample_ids = (15, 16, 17, 19, 20, 21, 23, 24, 25, 27, 28, 29, 1, 2, 7, 13)
        patches = []
        for pid in sample_ids:
            px, py = map(round, model_points.landmarks[pid][:2])
            patches.append(float(np.median(gray[py-6:py+7, px-6:px+7])))
        sunglasses = max(patches[:12]) < 37 and min(patches[12:]) > 65
        if sunglasses:
            for pid in range(14, 30):
                px, py, vis, _ = model_points.landmarks[pid]
                if vis != "outside":
                    model_points.landmarks[pid] = (px, py, "occluded", "sunglasses")
        return image, model_points, {"detected_faces": detected, "methods": {"mediapipe": 50},
                                     "eye_lenses_detected": sunglasses}

    box, evidence, _, shapes = analyze(image, grayscale, None, cfg, landmarks=True)
    require(box is not None, f"{name}: no pixel face box")
    x, y, w, h = box
    xyxy = x, y, x + w, y + h
    methods = Counter()
    if "moitrong" not in shapes and "moingoai" in shapes and evidence["mouth_aperture"] <= .255:
        shapes["moitrong"] = matching_seam(shapes["moingoai"])
    landmarks = {}
    for sk, definition in cfg.skeletons.items():
        for order, pid in enumerate(definition.ids):
            if sk in shapes:
                px, py = shapes[sk][order]
                landmarks[pid] = (px, py, "visible", "none")
                methods["contour"] += 1
            elif model_points is not None:
                landmarks[pid] = model_points.landmarks[pid]
                methods["mediapipe_fallback"] += 1
            else:
                landmarks[pid] = (x + w / 2, y + h / 2, "outside", "other")
                methods["unresolved"] += 1
    return image, FrameTruth(0, True, None, landmarks=landmarks, box=xyxy), {
        "detected_faces": detected, "methods": methods,
    }


def preview(path, image, truth, cfg):
    image = image.copy()
    x0, y0, x1, y1 = map(round, truth.box)
    cv2.rectangle(image, (x0, y0), (x1, y1), (22, 215, 240), 1)
    for sk, skeleton in cfg.skeletons.items():
        for a, b in skeleton.edges:
            x, y, v, _ = truth.landmarks[a]
            u, w, z, _ = truth.landmarks[b]
            if v != "outside" and z != "outside":
                cv2.line(image, (round(x), round(y)), (round(u), round(w)), (98, 205, 102), 1)
        for pid in skeleton.ids:
            x, y, vis, _ = truth.landmarks[pid]
            if vis != "outside":
                xy = round(x), round(y)
                cv2.circle(image, xy, 2, (0, 205, 240), -1)
                cv2.putText(image, str(pid), (xy[0] + 2, xy[1] - 3), cv2.FONT_HERSHEY_SIMPLEX, .30, (50, 250, 250), 1)
    require(cv2.imwrite(str(path), image), f"failed to save {path}")
    return cv2.resize(image, (320, 240), interpolation=cv2.INTER_AREA)


def timeline(clip, truths, cfg):
    rows = frame_attr_values(truths, cfg)
    attrs = list(cfg.taxonomy["state_fields"]) + list(cfg.taxonomy["event_fields"]) + ["can_review"]
    with (WORK / f"{clip}-timeline.csv").open("w", newline="", encoding="utf-8") as fp:
        writer = csv.DictWriter(fp, fieldnames=["frame", "outside", *attrs])
        writer.writeheader()
        for i, row in enumerate(rows):
            writer.writerow({"frame": i, "outside": row is None, **(row or {})})
    for field in attrs:
        allowed = cfg.taxonomy["state_fields"].get(field, cfg.taxonomy["event_fields"].get(field, ["true", "false"]))
        require(all(row is None or row[field] in allowed for row in rows), f"invalid enum in {field}")
    report = {}
    for event, definition in event_defs(cfg).items():
        field = definition["attribute"]
        vals = [r[field] if r is not None else None for r in rows]
        report[field] = [{"start": row.start, "end": row.end, "status": row.status}
                         for row in event_rows_from_attr(vals, clip_id=clip, driver_id="drv-g03",
                                                        event=event, rule=definition["rule"],
                                                        fps_num=cfg.fps_num, fps_den=cfg.fps_den)]
    report["outside"] = list(runs(rows, lambda row: row is None))
    report["review_frames"] = sum(row is not None and row["can_review"] == "true" for row in rows)
    return report


def state_preview(clip, truths, report):
    cuts = {0, 479}
    for key in ("eye", "head", "gaze", "mouth"):
        last = None
        for truth in truths:
            value = truth.states[key] if truth.visible else None
            if value != last:
                cuts.update((max(0, truth.frame - 1), truth.frame, min(479, truth.frame + 1)))
            last = value
    for field in ("eyes_closed_event", "yawn_event", "phone_event"):
        for event in report[field]:
            for edge in (event["start"], event["end"]):
                cuts.update(range(max(0, edge - 2), min(480, edge + 3)))
    tiles = []
    for i, image in enumerate(frames(MEDIA / f"{clip}.mp4")):
        if i not in cuts:
            continue
        truth = truths[i]
        if truth.visible:
            x, y, x2, y2 = map(round, truth.box)
            cv2.rectangle(image, (x, y), (x2, y2), (24, 221, 247), 2)
            labels = " ".join(truth.states[key] for key in ("eye", "head", "gaze", "mouth"))
        else:
            labels = "outside"
        tile = cv2.resize(image, (320, 240), interpolation=cv2.INTER_AREA)
        cv2.rectangle(tile, (0, 219), (319, 239), (15, 15, 15), cv2.FILLED)
        cv2.putText(tile, f"{i:03d} {labels}", (4, 232), cv2.FONT_HERSHEY_SIMPLEX, .4, (245, 245, 245), 1)
        tiles.append(tile)
    tiles.extend(np.zeros_like(tiles[0]) for _ in range((-len(tiles)) % 4))
    sheet = np.vstack([np.hstack(tiles[i:i + 4]) for i in range(0, len(tiles), 4)])
    require(cv2.imwrite(str(WORK / "overlays" / f"{clip}-state-boundaries.png"), sheet),
            f"{clip}: state preview failed")


def draft(cfg, tasks, model_path):
    WORK.mkdir(parents=True, exist_ok=True)
    overlays = WORK / "overlays"
    overlays.mkdir(exist_ok=True)
    centres = face_centres(Path("data/README_day21-g03.md"))
    started = time.perf_counter()
    options = vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(model_path)), num_faces=4,
        min_face_detection_confidence=.22, min_face_presence_confidence=.23,
    )
    evidence = {"tasks": {}, "model_sha256": sha(model_path), "baseline": "AI-assisted, raw pixels only"}
    tiles = []
    with vision.FaceLandmarker.create_from_options(options) as model:
        for name, task in tasks.items():
            clip = task["clip_id"]
            if task["type"] == "state":
                truths, endpoints = state_truths(clip, cfg)
                for t in truths:
                    if t.visible:
                        x, y, x2, y2 = t.box
                        require(0 <= x < x2 <= 640 and 0 <= y < y2 <= 480, f"{clip}: invalid face box")
                tracks = [build_state_track(truths, cfg, SymbolicIndex(state_labels(cfg)),
                                            driver_id="drv-g03", box_every=1)]
                tracks[0]["source"] = "auto"
                shapes = []
                counts = timeline(clip, truths, cfg) | {"eye_aperture_endpoints": endpoints, "frames": len(truths)}
                state_preview(clip, truths, counts)
            else:
                shapes, tracks = [], []
                counts = {"images": {}}
                idx = SymbolicIndex(skeleton_labels(cfg))
                for i, image_name in enumerate(task["frame_names"]):
                    image, truth, methods = landmark_truth(image_name, cfg, model, centres)
                    h, w = image.shape[:2]
                    require(set(truth.landmarks) == set(range(50)), f"{image_name}: incomplete point IDs")
                    require(all(0 <= x <= w and 0 <= y <= h for x, y, _, _ in truth.landmarks.values()),
                            f"{image_name}: out-of-bounds landmarks")
                    x1, y1, x2, y2 = truth.box
                    require(0 <= x1 < x2 <= w and 0 <= y1 < y2 <= h, f"{image_name}: invalid face box")
                    shapes += build_landmark_shapes(i, truth, cfg, idx, group=i + 1,
                                                   face_uid=image_name.split("_", 1)[0] + "-drv")
                    tile = preview(overlays / f"{image_name}.png", image, truth, cfg)
                    cv2.putText(tile, image_name[:30], (5, 230), cv2.FONT_HERSHEY_SIMPLEX, .38, (240, 240, 240), 1)
                    tiles.append(tile)
                    counts["images"][image_name] = methods | {"visibility": Counter(r[2] for r in truth.landmarks.values())}
                for shape in shapes:
                    shape["source"] = "auto"
                    for child in shape.get("elements", []):
                        child["source"] = "auto"
            payload_path = WORK / f"{name}.json"
            save(payload_path, {"version": 0, "tags": [], "shapes": shapes, "tracks": tracks})
            evidence["tasks"][name] = counts | {"payload_sha256": sha(payload_path)}
    tiles.append(np.zeros_like(tiles[0]))
    require(cv2.imwrite(str(overlays / "contact-sheet.png"),
                        np.vstack([np.hstack(tiles[i:i + 2]) for i in range(0, len(tiles), 2)])), "contact sheet failed")
    evidence["compute_seconds"] = round(time.perf_counter() - started, 3)
    save(WORK / "draft-evidence.json", evidence)


def is_empty(raw):
    return not any(raw.get(kind) for kind in ("tracks", "shapes", "tags"))


def import_payloads(cfg, host, tasks, apply):
    require(local_host(load_credentials()["CVAT_HOST"]) == host, "CVAT host changed")
    client = CvatClient(host=host)
    evidence = json.loads((WORK / "draft-evidence.json").read_text(encoding="utf-8"))
    checked = []
    for name, task in tasks.items():
        tid = task["task_id"]
        live = client._req("GET", f"/api/tasks/{tid}").json()
        require(live["name"] == name and live["size"] == task["size"] and live["project_id"] == task["project_id"],
                f"{name}: live identity changed")
        if task["frame_names"]:
            require([r["name"] for r in client.task_meta(tid)["frames"]] == task["frame_names"], f"{name}: changed mapping")
        labels = client.task_labels(tid)
        expected = state_labels(cfg) if task["type"] == "state" else skeleton_labels(cfg)
        require(label_schema(labels) == label_schema(expected), f"{name}: changed schema")
        idx = LabelIndex(labels)
        path = WORK / f"{name}.json"
        require(sha(path) == evidence["tasks"][name]["payload_sha256"], f"{name}: payload changed after draft")
        payload = json.loads(path.read_text(encoding="utf-8"))
        numbers = resolve_payload(payload, idx)
        symbolic = canonical(payload)
        require(symbolize_payload(numbers, idx) == symbolic, f"{name}: mismatched symbolic and numeric payloads")
        before = client.get_annotations("tasks", tid)
        existing = symbolize_payload(before, idx)
        exact = existing == symbolic and not before.get("tags")
        require(is_empty(before) or exact, f"{name}: different existing annotation, preserve and review")
        print(f"{name} task={tid} tracks={len(numbers['tracks'])} shapes={len(numbers['shapes'])} "
              f"points={sum(len(x.get('elements', [])) for x in numbers['shapes'])} "
              f"existing={'exact' if exact else 'empty'}", flush=True)
        checked.append((name, tid, idx, numbers, symbolic, before, exact))
    if not apply:
        save(WORK / "dry-run-evidence.json", {"validated_payloads": evidence["tasks"], "written": False})
        return
    approval = json.loads((WORK / "dry-run-evidence.json").read_text(encoding="utf-8"))
    require(approval["validated_payloads"] == evidence["tasks"], "run dry-run after payload change")
    for name, tid, idx, numbers, symbolic, before, exact in checked:
        current = client.get_annotations("tasks", tid)
        require(current == before, f"{name}: annotations changed after validation")
        if not exact:
            save(WORK / f"{name}-pre-import.json", current)
            numbers["version"] = current["version"]
            client._req("PATCH", f"/api/tasks/{tid}/annotations", params={"action": "create"},
                        json=numbers, timeout=300, retries=0)
        actual = client.get_annotations("tasks", tid)
        save(WORK / f"{name}-readback.json", actual)
        require(not actual.get("tags") and symbolize_payload(actual, idx) == symbolic, f"{name}: CVAT readback differs")
        print(f"{name} readback verified", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["draft", "import"])
    parser.add_argument("--model", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    host, tasks = specification()
    cfg = load_config()
    if args.operation == "draft":
        require(not args.apply and args.model is not None, "draft accepts only --model")
        draft(cfg, tasks, args.model)
    else:
        import_payloads(cfg, host, tasks, args.apply)


if __name__ == "__main__":
    main()
