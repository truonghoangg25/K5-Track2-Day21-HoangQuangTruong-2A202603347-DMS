"""Extract conservative proposals from the supplied synthetic G03 pixels."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from dms_lab.config import load_config
from dms_lab.events import runs
from dms_lab.manifests import load_manifest
from dms_lab.schema import aggregate_eye

STATUS = "PRELABEL_NOT_REVIEWED"
PATCHES = {
    "longmaytrai": (.07, .01, .47, .18), "longmayphai": (.53, .01, .93, .18),
    "mattrai": (.09, .17, .48, .42), "matphai": (.52, .17, .91, .42),
    "songmui": (.32, .23, .68, .60), "moingoai": (.24, .52, .76, .81),
}


def face_box(image, gray, grayscale, previous):
    height, width = gray.shape
    if grayscale:
        mask = gray > 130
    else:
        b, g, r = np.moveaxis(image.astype(np.int16), -1, 0)
        mask = (r > 143) & (r - g > 16) & (g - b > 12)
    mask[:int(height * .20)] = False
    mask[int(height * .81):] = False
    mask[:, :int(width * .22)] = False
    mask[:, int(width * .79):] = False
    filled = cv2.morphologyEx(mask.astype("uint8"), cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    contours, _ = cv2.findContours(filled, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if not (width * .16 <= w <= width * .44 and height * .20 <= h <= height * .58):
            continue
        cx, cy = (x + w / 2, y + h / 2)
        target = (width / 2, height * .57) if previous is None else (
            previous[0] + previous[2] / 2, previous[1] + previous[3] / 2)
        cost = abs(cx - target[0]) / width + abs(cy - target[1]) / height
        candidates.append((cv2.contourArea(contour) / (1 + 5 * cost), x, y, w, h))
    if not candidates:
        return None
    _, x, y, w, h = max(candidates)
    return x, y, w, h


def patch(box, bounds, im):
    x, y, w, h = box
    x0, y0, x1, y1 = bounds
    a, b = x + round(x0 * w), y + round(y0 * h)
    c, d = x + round(x1 * w), y + round(y1 * h)
    return im[b:d, a:c], a, b


def envelope(mask, samples, closed):
    """Sample pixel extrema along columns. Missing columns leave the shape unproposed."""
    columns = np.flatnonzero(mask.any(axis=0))
    if len(columns) < 5:
        return None
    left, right = columns[0], columns[-1]
    if len(columns) < .78 * (right - left + 1):
        return None
    cuts = np.linspace(left, right, samples).round().astype(int)
    upper, lower = [], []
    for x in cuts:
        closest = int(columns[np.argmin(abs(columns - x))])
        ys = np.flatnonzero(mask[:, closest])
        upper.append((closest, int(ys[0])))
        lower.append((closest, int(ys[-1])))
    if not closed:
        return [(x, round((y + bottom[1]) / 2)) for (x, y), bottom in zip(upper, lower)]
    return [(upper[0][0], round((upper[0][1] + lower[0][1]) / 2)), *upper[1:-1],
            (upper[-1][0], round((upper[-1][1] + lower[-1][1]) / 2)), *reversed(lower[1:-1])]


def feature(gray_patch, face_width, kind):
    base = float(np.median(gray_patch))
    thresh = base - (38 if kind != "moingoai" else 26)
    mask = (gray_patch < thresh).astype(np.uint8)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    found = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if w < .075 * face_width or w > .42 * face_width:
            continue
        center_penalty = abs(x + w / 2 - gray_patch.shape[1] / 2) + abs(y + h / 2 - gray_patch.shape[0] / 2)
        found.append((w + .1 * cv2.contourArea(contour) - .55 * center_penalty, contour, w, h))
    if not found:
        return None
    _, contour, w, h = max(found, key=lambda item: item[0])
    segment = cv2.drawContours(np.zeros_like(mask), [contour], 0, 1, cv2.FILLED)
    return segment, w, h


def analyze(image, grayscale, previous, cfg, landmarks=False):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    box = face_box(image, gray, grayscale, previous)
    evidence = {}
    shapes = {}
    lower_occlusion = False
    if box:
        mouth_color, _, _ = patch(box, PATCHES["moingoai"], image)
        b, g, r = np.moveaxis(mouth_color.astype(np.int16), -1, 0)
        lower_occlusion = float(np.mean((b > 135) & (b - r > 22) & (g > r))) > .35
        for name, bounds in PATCHES.items():
            if name == "moingoai" and lower_occlusion:
                continue
            if grayscale and name.startswith("longmay"):
                bounds = (bounds[0], bounds[1], bounds[2], .24)
            tile, x0, y0 = patch(box, bounds, gray)
            if name == "songmui":
                darkness = float(np.median(tile)) - 16
                base = (tile < darkness).astype(np.uint8)
                ys = np.flatnonzero(base.sum(axis=1) >= 2)
                if len(ys) and ys[-1] - ys[0] > tile.shape[0] * .30:
                    coords = []
                    for y in np.linspace(ys[0], ys[-1], 4).astype(int):
                        window = base[max(0,y-2):y+3]
                        _, xs = np.nonzero(window)
                        if len(xs):
                            coords.append((round(float(np.median(xs))) + x0, int(y) + y0))
                    if len(coords) == 4:
                        evidence["nose_tip_offset"] = round((coords[-1][0] - box[0] - box[2] / 2) / box[2], 3)
                        evidence["nose_tip_height"] = round((coords[-1][1] - box[1]) / box[3], 3)
                        if landmarks:
                            shapes[name] = coords
                continue
            part = feature(tile, box[2], name)
            if part is None:
                continue
            mask, w, h = part
            cfg_shape = cfg.skeletons[name]
            dark_fraction = round(float(np.count_nonzero(tile < 52) / tile.size), 3)
            eyepart = name in ("mattrai", "matphai")
            possibly_occluded = eyepart and (h / w > .57 or dark_fraction > .23 or w / box[2] > .26)
            evidence[name] = dict(aperture=round(h / w, 3), dark_fraction=dark_fraction,
                                  possible_occlusion=possibly_occluded)
            if eyepart and not possibly_occluded and .13 < h / w < .57:
                yy, xx = np.nonzero((tile < 48) & (mask > 0))
                if len(xx) >= 6:
                    mid = np.flatnonzero(mask.any(axis=0))
                    evidence[name]["pupil_offset"] = round((float(np.median(xx)) - (mid[0] + mid[-1]) / 2) / w, 3)
            if landmarks and not possibly_occluded:
                n = len(cfg_shape.ids) // 2 + 1 if cfg_shape.closed else len(cfg_shape.ids)
                out = envelope(mask, n, cfg_shape.closed)
                if out and len(set(p[0] for p in out)) >= n:
                    shapes[name] = [(x + x0, y + y0) for x, y in out]
            if name == "moingoai":
                if h / w >= .22:
                    inside = (tile < min(65, float(np.median(tile)) - 65)) & (mask > 0)
                    inner = envelope(inside, 5, True)
                    if landmarks and inner and len(set(p[0] for p in inner)) >= 5:
                        shapes["moitrong"] = [(x + x0, y + y0) for x, y in inner]
                evidence["mouth_aperture"] = round(h / w, 3)

    def eye(name):
        p = evidence.get(name)
        if not p or p["possible_occlusion"]:
            return "unknown"
        # Aperture is an image heuristic. Intermediate apertures are left to the reviewer.
        if p["aperture"] <= .15:
            return "closed"
        if p["aperture"] >= .36:
            return "open"
        return "half" if .23 <= p["aperture"] <= .32 else "unknown"

    left, right = eye("mattrai"), eye("matphai")
    agg, asymmetry = aggregate_eye(left, right)
    mouth_ratio = evidence.get("mouth_aperture")
    mouth = "occluded" if lower_occlusion else "closed" if mouth_ratio is not None and mouth_ratio < .25 else "unknown"
    evidence["possible_lower_occlusion"] = lower_occlusion
    reason = asymmetry or ("missing_frame" if not box else
                           "occlusion" if lower_occlusion or any(row.get("possible_occlusion") for row in evidence.values()
                                              if isinstance(row, dict)) else "ambiguous_target")
    state = dict(role="driver", driver_id="drv-g03", eye_left=left, eye_right=right, eye=agg,
                 mouth=mouth, head="unknown", gaze="unknown", review_reason=reason, can_review="true",
                 yawn_event="unknown", eyes_closed_event="unknown", phone_event="unknown")
    return box, evidence, state, shapes


def make_proposals(manifest_dir, media):
    cfg = load_config()
    man = load_manifest(manifest_dir)
    if man.errors:
        raise ValueError("invalid manifest")
    output = {"status": STATUS, "clips": {}, "anchors": [], "queue": []}
    for clip, clip_meta in man.clips.items():
        if clip_meta["modality"] not in ("synthetic_rgb", "simulated_gray") or not clip.startswith("g03-"):
            continue
        grayscale = clip_meta["modality"] == "simulated_gray"
        path = media / f"{clip}.mp4"
        capture = cv2.VideoCapture(str(path))
        frames = []
        previous = None
        try:
            while True:
                ok, image = capture.read()
                if not ok:
                    break
                box, evidence, state, _ = analyze(image, grayscale, previous, cfg)
                frames.append({"frame": len(frames), "box_xywh": box, "visibility": "candidate_visible" if box else "unknown",
                               "attributes": state, "evidence": evidence})
                previous = box  # no propagated labels or boxes across a missed observation
        finally:
            capture.release()
        if len(frames) != int(clip_meta["frame_count"]):
            raise ValueError(f"{clip}: decoded {len(frames)} frames, expected {clip_meta['frame_count']}")
        signatures = [(r["visibility"], tuple(r["attributes"].values())) for r in frames]
        starts = [i for i, s in enumerate(signatures) if i == 0 or s != signatures[i-1]]
        for start, stop in zip(starts, starts[1:] + [len(frames)]):
            r = frames[start]
            output["queue"].append(dict(clip=clip, start=start, end=stop - 1,
                                        reason=r["attributes"]["review_reason"], status=STATUS))
        for start, end in runs([r["attributes"]["eye"] == "closed" for r in frames], bool):
            if end - start + 1 >= 16:
                output["queue"].append(dict(clip=clip, start=start, end=end, reason="verify_closed_run", status=STATUS))
        output["clips"][clip] = dict(frames=frames, keyframes=starts, modality=clip_meta["modality"])
        for row in man.frame_map:
            if row["clip_id"] != clip or not row.get("image_name"):
                continue
            path = media / "anchors" / Path(row["image_name"]).name
            image = cv2.imread(str(path))
            if image is None:
                raise ValueError(f"cannot read {path.name}")
            box, evidence, _, shapes = analyze(image, grayscale, None, cfg, landmarks=True)
            points = [
                {"id": i, "skeleton": name, "xy": list(shapes[name][n]) if name in shapes else None,
                 "status": STATUS if name in shapes else "needs_manual"}
                for name, skeleton in cfg.skeletons.items() for n, i in enumerate(skeleton.ids)
            ]
            output["anchors"].append(dict(clip=clip, frame=int(row["source_frame"]), image=path.name,
                                          box_xywh=box, points=points, evidence=evidence, status=STATUS))
    if set(output["clips"]) != {"g03-c1", "g03-c2", "g03-c3"} or len(output["anchors"]) != 9:
        raise ValueError("expected three G03 clips and nine synthetic anchors")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path("data/manifests"))
    parser.add_argument("--media", type=Path, default=Path("data/prepared"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    proposals = make_proposals(args.manifest, args.media)
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "proposals.json").open("x", encoding="utf-8") as f:
        json.dump(proposals, f, ensure_ascii=False)
    queue = proposals["queue"]
    with (args.out / "queue.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(queue[0]))
        writer.writeheader()
        writer.writerows(queue)
    counts = {clip: dict(frames=len(d["frames"]), localized=sum(row["box_xywh"] is not None for row in d["frames"]),
                         keyframes=len(d["keyframes"]), eye=dict(Counter(row["attributes"]["eye"] for row in d["frames"])))
              for clip, d in proposals["clips"].items()}
    print(json.dumps(dict(status=STATUS, clips=counts, anchors=len(proposals["anchors"]),
                          anchor_points=sum(p["xy"] is not None for im in proposals["anchors"] for p in im["points"]),
                          queue=len(queue)), indent=2))


if __name__ == "__main__":
    main()
