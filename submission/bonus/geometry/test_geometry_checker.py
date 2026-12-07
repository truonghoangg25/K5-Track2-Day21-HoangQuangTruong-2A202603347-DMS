from copy import deepcopy
from math import cos, sin
from pathlib import Path

import pytest

from dms_lab.config import load_config
from dms_lab.student_extensions.protocol import ExtensionContext
from submission.bonus.geometry.checker import EXTENSION


def contour(center, w, h, n):
    x, y = center
    top = [(x - w / 2 + j * w / n, y - h * sin(j * 3.14159265 / n)) for j in range(n + 1)]
    return top + [(u, 2 * y - v) for u, v in reversed(top[1:-1])]


def case(name):
    cfg = load_config()
    key = dict(clip_id="experiment", source_frame="0", image_name="experiment.png",
               face_uid="test-face", group_id="1", role="driver", width="4000", height="4000")
    shape = {
        "longmaytrai": [(23 + i * 4, 32) for i in range(5)],
        "longmayphai": [(61 + i * 3, 32) for i in range(5)],
        "songmui": [(50 + i, 44 + i * 6) for i in range(4)],
        "mattrai": contour((32, 42), 21, 3, 4),
        "matphai": contour((67, 43), 11 if name == "pose" else 20, 3, 4),
        "moingoai": contour((51, 76), 37, 6, 6),
        "moitrong": contour((51, 76), 24, 3, 4),
    }
    if name == "closed_eye":
        shape["mattrai"] = contour((32, 42), 21, 0, 4)
        shape["matphai"] = contour((67, 43), 20, 0, 4)
    if name == "closed_mouth":
        shape["moingoai"] = contour((51, 76), 37, 0, 6)
        shape["moitrong"] = contour((51, 76), 24, 0, 4)
    if name == "swap_ids":
        eye = shape["mattrai"]
        eye[1], eye[5] = eye[5], eye[1]
    if name == "reversed_arcs":
        eye = shape["mattrai"]
        shape["mattrai"] = eye[:1] + list(reversed(eye[1:]))
    if name in {"inner_outside", "scaled_defect", "tiny_escape", "hidden_defect"}:
        x, y = shape["moitrong"][2]
        shape["moitrong"][2] = (x, y - (4 if name == "tiny_escape" else 13))
    box = {**key, "x1": "0", "x2": "100", "y1": "0", "y2": "100", "n_boxes": "1"}
    landmarks = []
    for label, points in shape.items():
        for pid, (x, y) in zip(cfg.skeletons[label].ids, points):
            if name == "pose":
                x, y = 50 + (x - 50) * cos(0.38) - (y - 50) * sin(0.38), 50 + (x - 50) * sin(0.38) + (y - 50) * cos(0.38)
            r = dict(key, skeleton=label, point_id=str(pid), x=str(x), y=str(y),
                     visibility="visible", visibility_reason="none", task_id="", source_object_id=f"0:{label}")
            if name == "masked" and label in {"moingoai", "moitrong"}:
                r.update(visibility="outside", visibility_reason="mask", x="", y="")
            if name == "hidden_defect" and pid == 44:
                r.update(visibility="occluded", visibility_reason="hand")
            if name == "missing_coordinate" and pid == 17:
                r.update(x="", visibility="outside", visibility_reason="hair")
            if name in {"scaled", "scaled_defect"}:
                r.update(x=str(3 * x + 9), y=str(3 * y + 100))
            landmarks.append(r)
    if name in {"scaled", "scaled_defect"}:
        box.update(x1="9", x2="309", y1="100", y2="400")
    return ExtensionContext(Path("."), cfg, [], landmarks, [box], [])


CASES = {
    "valid": (False, set()), "closed_eye": (False, set()), "closed_mouth": (False, set()),
    "swap_ids": (True, {"X_EDGE_CROSS"}), "reversed_arcs": (True, {"X_POINT_ORDER"}),
    "inner_outside": (True, {"X_INNER_LIP"}), "scaled_defect": (True, {"X_INNER_LIP"}),
    "tiny_escape": (True, set()), "hidden_defect": (True, set()), "scaled": (False, set()),
    "pose": (False, set()), "masked": (False, set()), "missing_coordinate": (False, set()),
}


@pytest.mark.parametrize("name", CASES)
def test_geometry(name):
    ctx = case(name)
    original = deepcopy(ctx.landmarks)
    assert {i.rule_id for i in EXTENSION.run(ctx)} == CASES[name][1]
    assert ctx.landmarks == original
