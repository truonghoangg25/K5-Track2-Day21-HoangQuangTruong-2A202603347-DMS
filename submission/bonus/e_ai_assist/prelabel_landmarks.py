"""Bonus E · AI assist: local MediaPipe pre-labels for the landmark tasks of this machine.

Everything runs locally: images are read from data/prepared/anchors, MediaPipe FaceLandmarker runs on this CPU, and the
draft is written only to the local CVAT. Nothing is sent to an external service.

The draft is NOT a label. MediaPipe marks every point ``visible``: the annotator must review every point in CVAT, set
``occluded`` / ``outside`` + ``visibility_reason`` (hand, mask, sunglasses, profile...) and move points to the guideline
positions (STUDENT_LAB.md §4.3).

Usage (repo root, venv active):
    python submission/bonus/e_ai_assist/prelabel_landmarks.py            # dry-run: detect, save JSON, write nothing
    python submission/bonus/e_ai_assist/prelabel_landmarks.py --apply    # add the draft to frames that are still empty

Frames that already have shapes in CVAT are skipped, so this never overwrites manual work.
Model: work/models/face_landmarker.task (MediaPipe FaceLandmarker float16 v1).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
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
from dms_lab.cvat_build import LabelIndex, build_landmark_shapes  # noqa: E402

# Lab point ID -> MediaPipe face-mesh index (478-point topology). Left/right "theo ảnh": the image-left eye/brow is the
# subject's RIGHT one in MediaPipe naming. Fractions (¼, ½, ¾ / 1/6..5/6) follow STUDENT_LAB.md §4.3, picked as the
# nearest mesh vertex along each contour, so expect small offsets that the reviewer fixes.
MP_INDEX = {
    # longmaytrai 0-4: image-left brow, outer -> inner (upper brow contour)
    0: 70, 1: 63, 2: 105, 3: 66, 4: 107,
    # longmayphai 5-9: image-right brow, inner -> outer
    5: 336, 6: 296, 7: 334, 8: 293, 9: 300,
    # songmui 10-13: bridge top -> tip
    10: 168, 11: 197, 12: 5, 13: 4,
    # mattrai 14-21: 14 outer, 15-17 upper ¼ ½ ¾, 18 inner, 19-21 lower ¾ ½ ¼
    14: 33, 15: 161, 16: 159, 17: 157, 18: 133, 19: 154, 20: 145, 21: 163,
    # matphai 22-29: 22 inner, 23-25 upper ¼ ½ ¾, 26 outer, 27-29 lower ¾ ½ ¼
    22: 362, 23: 384, 24: 386, 25: 388, 26: 263, 27: 390, 28: 374, 29: 381,
    # moingoai 30-41: 30 left corner, 31-35 upper 1/6..5/6, 36 right corner, 37-41 lower right -> left
    30: 61, 31: 40, 32: 39, 33: 0, 34: 269, 35: 270, 36: 291, 37: 321, 38: 405, 39: 17, 40: 181, 41: 91,
    # moitrong 42-49: 42 inner left, 43-45 upper ¼ ½ ¾, 46 inner right, 47-49 lower right -> left
    42: 78, 43: 81, 44: 13, 45: 311, 46: 308, 47: 402, 48: 14, 49: 178,
}
assert sorted(MP_INDEX) == list(range(50))


def face_centres(readme: Path) -> dict[str, tuple[float, float]]:
    """Image name -> (x, y) of the face to label, from the group package README table."""
    out = {}
    if readme.exists():
        for m in re.finditer(r"`([^`]+\.jpg)`\s*\|[^|]*\|\s*\((\d+),\s*(\d+)\)", readme.read_text(encoding="utf-8")):
            out[m.group(1)] = (float(m.group(2)), float(m.group(3)))
    return out


def face_uid_for(image_name: str) -> str:
    # g03-c1_f00028.png -> g03-c1-drv ; g03-c1r_lapa_xxx.jpg -> g03-c1r-drv
    return image_name.split("_", 1)[0] + "-drv"


def detect(landmarker, path: Path, centre: tuple[float, float] | None):
    bgr = cv2.imread(str(path))
    if bgr is None:
        raise RuntimeError(f"cannot read {path}")
    h, w = bgr.shape[:2]
    img = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)))
    res = landmarker.detect(img)
    faces = [np.array([(p.x * w, p.y * h) for p in f]) for f in res.face_landmarks]
    if not faces:
        return None, (w, h), 0
    if centre is not None:
        pick = min(faces, key=lambda P: float(np.hypot(*(P.mean(axis=0) - centre))))
    else:  # synthetic cabin images: the largest face is the driver
        pick = max(faces, key=lambda P: float(np.ptp(P[:, 0]) * np.ptp(P[:, 1])))
    return pick, (w, h), len(faces)


def to_truth(P: np.ndarray, size: tuple[int, int]) -> SimpleNamespace:
    w, h = size
    x0, y0 = P.min(axis=0)
    x1, y1 = P.max(axis=0)
    box = [max(0.0, float(x0)), max(0.0, float(y0)), min(float(w), float(x1)), min(float(h), float(y1))]
    lms = {}
    for pid, j in MP_INDEX.items():
        x, y = float(P[j][0]), float(P[j][1])
        inside = 0 <= x <= w and 0 <= y <= h
        lms[pid] = (x, y, "visible", "none") if inside else (min(max(x, 0.0), w), min(max(y, 0.0), h), "outside", "out_of_image")
    return SimpleNamespace(box=box, landmarks=lms)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true", help="write the draft to CVAT (default: dry-run)")
    ap.add_argument("--tasks", default=str(REPO / "data/manifests/tasks.json"))
    ap.add_argument("--model", default=str(REPO / "work/models/face_landmarker.task"))
    ap.add_argument("--out", default=str(REPO / "work/prelabel"))
    ap.add_argument("--replica", type=int, default=1, choices=[1],
                    help="original tasks only: the independent copy (-r2) is never pre-labelled, otherwise both "
                         "annotators start from the same draft and the agreement measure is inflated")
    a = ap.parse_args()

    cfg = load_config()
    centres = face_centres(REPO / "data" / next((p.name for p in (REPO / "data").glob("README_day21-g*.md")), "none"))
    tasks = [t for t in json.loads(Path(a.tasks).read_text(encoding="utf-8"))["tasks"]
             if t["type"] == "landmark" and t["replica"] == a.replica]
    if not tasks:
        print("no landmark task in tasks.json")
        return 1
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    opts = vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=a.model), num_faces=5,
                                        min_face_detection_confidence=0.3, min_face_presence_confidence=0.3)
    client = CvatClient()
    with vision.FaceLandmarker.create_from_options(opts) as landmarker:
        for t in tasks:
            tid = t["task_id"]
            done = {s["frame"] for s in client.get_annotations("tasks", tid).get("shapes", [])}
            labels = LabelIndex(client.task_labels(tid))
            shapes, log = [], []
            for i, (name, f) in enumerate(zip(t["frame_names"], t["files"])):
                if i in done:
                    print(f"  {t['name']} frame {i} {name}: already has shapes in CVAT -> skip")
                    log.append({"frame": i, "image": name, "status": "skipped_existing"})
                    continue
                t0 = time.perf_counter()
                P, size, n = detect(landmarker, Path(f), centres.get(name))
                ms = round((time.perf_counter() - t0) * 1000)
                if P is None:
                    print(f"  {t['name']} frame {i} {name}: no face detected -> label by hand")
                    log.append({"frame": i, "image": name, "status": "no_face", "ms": ms})
                    continue
                truth = to_truth(P, size)
                shapes += build_landmark_shapes(i, truth, cfg, labels, group=i + 1, face_uid=face_uid_for(name))
                n_out = sum(1 for v in truth.landmarks.values() if v[2] == "outside")
                print(f"  {t['name']} frame {i} {name}: faces={n} -> draft 50 pts ({n_out} outside image), {ms} ms")
                log.append({"frame": i, "image": name, "status": "draft", "faces": n, "ms": ms, "box": truth.box,
                            "points": {str(k): v for k, v in truth.landmarks.items()}})
            meta = {"task": t["name"], "task_id": tid, "tool": f"mediapipe {mp.__version__} FaceLandmarker",
                    "status": "PRELABEL_NOT_REVIEWED", "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "frames": log}
            (out_dir / f"{t['name']}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
            if not shapes:
                continue
            if a.apply:
                client._req("PATCH", f"/api/tasks/{tid}/annotations", params={"action": "create"},
                            json={"version": 0, "tags": [], "shapes": shapes, "tracks": []}, timeout=300)
                print(f"[APPLY] {t['name']}: added {len(shapes)} shapes")
            else:
                print(f"[DRY-RUN] {t['name']}: would add {len(shapes)} shapes")
    if not a.apply:
        print("dry-run: nothing written to CVAT. Re-run with --apply.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
