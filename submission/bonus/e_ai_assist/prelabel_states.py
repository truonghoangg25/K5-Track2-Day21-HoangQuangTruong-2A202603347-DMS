"""Bonus E · AI assist: local draft of the face_state track for the state (video) tasks of this machine.

Everything runs locally (MediaPipe FaceLandmarker on this CPU, local CVAT only). The draft is NOT a label: the annotator
reviews every keyframe in CVAT against STUDENT_LAB.md §4.1–4.2 and fixes it.

What the draft contains, per frame (CVAT frame n = video frame n, CFR 30 fps):
  * face box from the mesh (padded), keyframe every --box-every frames, ``role=driver``, ``driver_id`` from the group
        package README (data/README_day21-gXX.md) or --driver-id;
  * eye_left / eye_right ("theo ảnh"): lid coverage = 1 - opening / clip's open reference (95th percentile)
        < 20 % open · 20–60 % half · >= 60 % closed (guideline says 80 %, but the mesh never fully closes the lids:
        measured max coverage ~0.75–0.79 on these clips; --closed-at), eye = guideline aggregate rule;
  * mouth: inner-lip opening / mouth width; closed below a small threshold; a wide opening lasting >= 1 s -> yawn,
        any other opening -> other_open (talk vs other_open vs yawn MUST be checked by the reviewer);
  * head: nose offset vs eye/mouth geometry relative to the clip median -> front / left / right / up / down ("theo ảnh");
        UNRELIABLE on the cartoon driver (measured yaw almost constant), review every head/gaze value;
  * gaze: never guessed from pixels it cannot see -> front = road, down = other, otherwise unknown + ambiguous_target;
  * no face detected -> track ``outside`` (could also be a hand/phone covering the face: check!);
  * events (yawn / eyes_closed / phone) are NOT predicted: they are derived from the draft states with the lab's own
        threshold rules (dms_lab.cvat_build.build_state_track), true at start and false at end+1.
Short flickers (< --min-run frames) are merged into the neighbouring value to avoid a keyframe on every frame.
The heuristics were tuned on nothing: they are guesses for the reviewer to correct, not measurements.

Usage (repo root, venv active):
    python submission/bonus/e_ai_assist/prelabel_states.py            # dry-run: analyse, save JSON, write nothing
    python submission/bonus/e_ai_assist/prelabel_states.py --apply    # add the draft track to state tasks still empty
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

import cv2  # noqa: E402
import mediapipe as mp  # noqa: E402
import numpy as np  # noqa: E402
from mediapipe.tasks.python import BaseOptions, vision  # noqa: E402

from dms_lab.config import load_config  # noqa: E402
from dms_lab.cvat_api import CvatClient  # noqa: E402
from dms_lab.cvat_build import LabelIndex, build_state_track  # noqa: E402

# MediaPipe mesh indices, image-left / image-right ("theo ảnh"; image-left = subject's right in MediaPipe naming)
EYE = {
    "eye_left":  {"corners": (33, 133), "pairs": [(160, 144), (159, 145), (158, 153)]},
    "eye_right": {"corners": (362, 263), "pairs": [(385, 380), (386, 374), (387, 373)]},
}
MOUTH_CORNERS, INNER_LIP = (61, 291), (13, 14)
NOSE_TIP, MOUTH_MID = 4, 0


def eye_ratio(P, spec):
    c0, c1 = P[spec["corners"][0]], P[spec["corners"][1]]
    width = float(np.linalg.norm(c1 - c0)) or 1.0
    return float(np.mean([np.linalg.norm(P[a] - P[b]) for a, b in spec["pairs"]])) / width


def aggregate_eye(l: str, r: str) -> tuple[str, str]:
    """Guideline §4.1 aggregate; returns (eye, review_reason or '')."""
    s = {l, r}
    if "occluded" in s:
        return "occluded", "occlusion"
    if "unknown" in s:
        return "unknown", "other"
    if l == r:
        return l, ""
    if s == {"half", "open"}:
        return "half", ""
    return "unknown", "asymmetric"  # closed with open/half


def smooth(seq: list, min_run: int) -> list:
    """Merge runs shorter than min_run into the previous run (first run: into the next)."""
    if min_run <= 1 or not seq:
        return list(seq)
    out = list(seq)
    changed = True
    while changed:
        changed = False
        runs, s = [], 0
        for i in range(1, len(out) + 1):
            if i == len(out) or out[i] != out[s]:
                runs.append((s, i - 1))
                s = i
        for k, (a, b) in enumerate(runs):
            if b - a + 1 < min_run and out[a] is not None and len(runs) > 1:
                fill = out[runs[k - 1][0]] if k > 0 else out[runs[k + 1][0]]
                if fill is None:
                    continue
                for i in range(a, b + 1):
                    out[i] = fill
                changed = True
                break
    return out


def analyse(video: Path, landmarker, fps: float):
    cap = cv2.VideoCapture(str(video))
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    frames = []
    i = 0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)))
        res = landmarker.detect_for_video(img, int(round(i * 1000 / fps)))
        if res.face_landmarks:
            P = np.array([(p.x * w, p.y * h) for p in res.face_landmarks[0]])
            x0, y0 = P.min(axis=0)
            x1, y1 = P.max(axis=0)
            pw, ph = (x1 - x0) * 0.08, (y1 - y0) * 0.08
            box = [max(0.0, x0 - pw), max(0.0, y0 - ph), min(float(w), x1 + pw), min(float(h), y1 + ph)]
            eyes_y = (P[33][1] + P[263][1]) / 2
            eye_dist = float(np.linalg.norm(P[263] - P[33])) or 1.0
            mouth_w = float(np.linalg.norm(P[MOUTH_CORNERS[1]] - P[MOUTH_CORNERS[0]])) or 1.0
            frames.append({
                "box": [round(float(v), 2) for v in box],
                "ear": {k: eye_ratio(P, s) for k, s in EYE.items()},
                "mar": float(np.linalg.norm(P[INNER_LIP[1]] - P[INNER_LIP[0]])) / mouth_w,
                # + : nose toward image right; pitch ratio grows when the head turns down
                "yaw": float(P[NOSE_TIP][0] - (P[33][0] + P[263][0]) / 2) / eye_dist,
                "pitch": float((P[NOSE_TIP][1] - eyes_y) / ((P[MOUTH_MID][1] - eyes_y) or 1.0)),
            })
        else:
            frames.append(None)
        i += 1
    cap.release()
    return frames


def draft_states(frames, fps: float, min_run: int, half_at: float = 0.2, closed_at: float = 0.6):
    seen = [f for f in frames if f]
    if not seen:
        return [None] * len(frames)
    ref = {k: float(np.percentile([f["ear"][k] for f in seen], 95)) or 1.0 for k in EYE}
    pitch0 = float(np.median([f["pitch"] for f in seen]))
    yaw0 = float(np.median([f["yaw"] for f in seen]))
    n = len(frames)
    eyes = {}
    for k in EYE:
        seq = []
        for f in frames:
            if f is None:
                seq.append(None)
                continue
            cov = 1.0 - min(1.0, f["ear"][k] / ref[k])
            seq.append("open" if cov < half_at else "half" if cov < closed_at else "closed")
        eyes[k] = smooth(seq, min_run)
    # mouth: closed / open; long wide openings -> yawn
    mar = [f["mar"] if f else None for f in frames]
    m_open = smooth([None if v is None else ("open" if v > 0.08 else "closed") for v in mar], min_run)
    mouth = list(m_open)
    s = 0
    while s < n:
        if mouth[s] == "open":
            e = s
            while e + 1 < n and mouth[e + 1] == "open":
                e += 1
            wide = np.mean([mar[i] for i in range(s, e + 1)]) > 0.35
            val = "yawn" if wide and (e - s + 1) >= round(fps) else "other_open"
            for i in range(s, e + 1):
                mouth[i] = val
            s = e + 1
        else:
            s += 1
    head = smooth([None if f is None else
                   "left" if f["yaw"] - yaw0 < -0.18 else "right" if f["yaw"] - yaw0 > 0.18 else
                   "down" if f["pitch"] - pitch0 > 0.15 else "up" if f["pitch"] - pitch0 < -0.15 else "front"
                   for f in frames], min_run)
    out = []
    for i in range(n):
        if frames[i] is None:
            out.append(None)
            continue
        el, er = eyes["eye_left"][i], eyes["eye_right"][i]
        eye, reason = aggregate_eye(el, er)
        hd = head[i]
        if hd == "front":
            gaze = "road"
        elif hd == "down":
            gaze = "other"
        else:
            gaze, reason = "unknown", reason or "ambiguous_target"
        st = {"eye_left": el, "eye_right": er, "eye": eye, "mouth": mouth[i], "head": hd, "gaze": gaze,
              "review_reason": reason or "none", "can_review": "true" if reason else "false"}
        out.append(st)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true", help="write the draft track to CVAT (default: dry-run)")
    ap.add_argument("--tasks", default=str(REPO / "data/manifests/tasks.json"))
    ap.add_argument("--driver-id", help="default: read from data/README_day21-gXX.md")
    ap.add_argument("--model", default=str(REPO / "work/models/face_landmarker.task"))
    ap.add_argument("--out", default=str(REPO / "work/prelabel"))
    ap.add_argument("--replica", type=int, default=1, choices=[1],
                    help="original tasks only: the independent copy (-r2) is never pre-labelled, otherwise both "
                         "annotators start from the same draft and the agreement measure is inflated")
    ap.add_argument("--box-every", type=int, default=10, help="box keyframe every N frames")
    ap.add_argument("--min-run", type=int, default=3, help="merge state runs shorter than N frames")
    ap.add_argument("--half-at", type=float, default=0.2, help="draft lid coverage for half (guideline 20 %%)")
    ap.add_argument("--closed-at", type=float, default=0.6,
                    help="draft lid coverage for closed: guideline is 80 %%, but the MediaPipe mesh never closes the lids "
                         "fully (measured max ~0.75-0.79 on these clips), so 0.6 is used for the draft")
    a = ap.parse_args()

    cfg = load_config()
    fps = cfg.fps_num / cfg.fps_den
    driver_id = a.driver_id
    if not driver_id:  # the group package README: "Track attribute `driver_id` for all three clips: `drv-g03`."
        for readme in (REPO / "data").glob("README_day21-g*.md"):
            m = re.search(r"`driver_id`[^`]*`(drv-[^`]+)`", readme.read_text(encoding="utf-8"))
            if m:
                driver_id = m.group(1)
    if not driver_id:
        print("driver_id not found in data/README_day21-gXX.md: pass --driver-id drv-gXX")
        return 1
    tasks = [t for t in json.loads(Path(a.tasks).read_text(encoding="utf-8"))["tasks"]
             if t["type"] == "state" and t["replica"] == a.replica]
    if not tasks:
        print("no state task in tasks.json")
        return 1
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    client = CvatClient()
    for t in tasks:
        tid = t["task_id"]
        ann = client.get_annotations("tasks", tid)
        if ann.get("tracks") or ann.get("shapes"):
            print(f"{t['name']}: already has annotations in CVAT -> skip (never overwrites manual work)")
            continue
        opts = vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=a.model),
                                            running_mode=vision.RunningMode.VIDEO, num_faces=1,
                                            min_face_detection_confidence=0.3, min_face_presence_confidence=0.3,
                                            min_tracking_confidence=0.3)
        t0 = time.perf_counter()
        with vision.FaceLandmarker.create_from_options(opts) as lm:
            frames = analyse(Path(t["files"][0]), lm, fps)
        states = draft_states(frames, fps, a.min_run, a.half_at, a.closed_at)
        secs = round(time.perf_counter() - t0, 1)
        last_box = next((f["box"] for f in frames if f), [0.0, 0.0, 10.0, 10.0])
        truths = []
        for f, st in zip(frames, states):
            if f:
                last_box = f["box"]
            truths.append(SimpleNamespace(visible=st is not None, states=st, box=last_box))
        labels = LabelIndex(client.task_labels(tid))
        track = build_state_track(truths, cfg, labels, driver_id=driver_id, box_every=a.box_every)
        n_key = sum(1 for sh in track["shapes"])
        missing = sum(1 for f in frames if f is None)
        summary = {k: dict(Counter(st[k] for st in states if st)) for k in ("eye", "mouth", "head", "gaze")}
        evs = {}
        for k in ("yawn_event", "eyes_closed_event", "phone_event"):
            spec = labels.attr_id("face_state", k)
            starts = [sh["frame"] for sh in track["shapes"]
                      if any(x["spec_id"] == spec and x["value"] == "true" for x in sh["attributes"])]
            evs[k] = starts
        print(f"{t['name']}: {len(frames)} frames in {secs}s, no face on {missing}, {n_key} keyframes")
        for k, v in summary.items():
            print(f"    {k:6s} {v}")
        print(f"    event keyframes with true: {evs}")
        (out_dir / f"{t['name']}.json").write_text(json.dumps({
            "task": t["name"], "task_id": tid, "tool": f"mediapipe {mp.__version__} FaceLandmarker (VIDEO)",
            "status": "PRELABEL_NOT_REVIEWED", "seconds": secs, "summary": summary, "frames": frames, "states": states},
            indent=1), encoding="utf-8")
        if a.apply:
            client._req("PATCH", f"/api/tasks/{tid}/annotations", params={"action": "create"},
                        json={"version": 0, "tags": [], "shapes": [], "tracks": [track]}, timeout=300)
            print(f"[APPLY] {t['name']}: added 1 track with {n_key} keyframes")
        else:
            print(f"[DRY-RUN] {t['name']}: would add 1 track with {n_key} keyframes")
    if not a.apply:
        print("dry-run: nothing written to CVAT. Re-run with --apply.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
