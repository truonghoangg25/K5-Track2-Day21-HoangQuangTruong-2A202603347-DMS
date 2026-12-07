"""Read-only geometry checks using the v1.1 skeleton order."""

from collections import defaultdict
from itertools import combinations
from math import hypot, isfinite

from dms_lab.report import Issue

CORNERS = {"mattrai": (14, 18), "matphai": (22, 26), "moingoai": (30, 36), "moitrong": (42, 46)}


def orientation(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def straddles(a, b, c, d):
    length = hypot(b[0] - a[0], b[1] - a[1])
    if length < 0.002:
        return False
    x, y = sorted((orientation(a, b, c) / length, orientation(a, b, d) / length))
    return x < -0.001 and y > 0.001


def distance_to_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length_sq = dx * dx + dy * dy
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length_sq if length_sq else 0
    t = min(1, max(0, t))
    return hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def in_or_near_polygon(p, edges, tolerance):
    if any(distance_to_segment(p, a, b) <= tolerance for a, b in edges):
        return True
    x, y = p
    crossings = sum((a[1] > y) != (b[1] > y) and
                    x < a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) for a, b in edges)
    return crossings % 2 == 1


def face_key(row):
    return tuple(str(row.get(k, "")) for k in ("clip_id", "source_frame", "image_name", "face_uid", "group_id"))


def face_transform(row):
    try:
        x1, y1, x2, y2 = (float(row[k]) for k in ("x1", "y1", "x2", "y2"))
        scale = hypot(x2 - x1, y2 - y1)
        if x2 > x1 and y2 > y1 and isfinite(scale):
            return x1, y1, scale
    except (KeyError, TypeError, ValueError):
        pass
    return None


class GeometryChecker:
    name = "Geometry"
    rule_ids = ("X_EDGE_CROSS", "X_POINT_ORDER", "X_INNER_LIP")

    def run(self, ctx):
        points = defaultdict(lambda: defaultdict(dict))
        dupes = set()
        transforms = {face_key(r): face_transform(r) for r in ctx.faces}
        for r in ctx.landmarks:
            key = face_key(r)
            if not transforms.get(key) or r.get("visibility") != "visible":
                continue
            try:
                pid, x, y = int(r["point_id"]), float(r["x"]), float(r["y"])
            except (KeyError, TypeError, ValueError):
                continue
            if not isfinite(x) or not isfinite(y):
                continue
            skeleton = r["skeleton"]
            if pid in points[key][skeleton]:
                dupes.add((key, skeleton))
            x0, y0, scale = transforms[key]
            points[key][skeleton][pid] = ((x - x0) / scale, (y - y0) / scale)
        issues = []
        for key, clusters in points.items():
            if not key[1].isdigit():
                continue
            clip, frame, image, uid, _ = key

            def flag(rule, skeleton, observed, expected, point_id="", severity="review"):
                issues.append(Issue(rule, severity, clip_id=clip, source_frame_start=int(frame),
                                    source_frame_end=int(frame), face_uid=uid, point_id=point_id,
                                    field=skeleton, observed=observed, expected=expected, evidence_ref=image))

            outer = None
            for name, cluster in ctx.cfg.skeletons.items():
                if (key, name) in dupes:
                    continue
                ids = cluster.ids
                coords = clusters.get(name, {})
                pairs = list(zip(ids, ids[1:]))
                if cluster.closed:
                    pairs.append((ids[-1], ids[0]))
                segments = [(i, j, coords[i], coords[j]) for i, j in pairs if i in coords and j in coords]
                crossings = [(i, j, k, l) for (i, j, a, b), (k, l, c, d) in combinations(segments, 2)
                             if len({i, j, k, l}) == 4 and straddles(a, b, c, d) and straddles(c, d, a, b)]
                if crossings:
                    flag("X_EDGE_CROSS", name, str(crossings), "no proper crossing of visible edges", severity="error")
                    continue
                if name == "moingoai" and all(i in coords for i in ids):
                    outer = [(a, b) for _, _, a, b in segments]
                if name in CORNERS and all(i in coords for i in ids):
                    left, right = CORNERS[name]
                    a, b = coords[left], coords[right]
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    width = hypot(dx, dy)
                    if width < 0.015:
                        continue
                    split = ids.index(right)
                    bottom = list(reversed(ids[split + 1:]))
                    upper = ids[1:split]
                    for path in (upper, bottom):
                        along = [((coords[i][0] - a[0]) * dx + (coords[i][1] - a[1]) * dy) / width
                                 for i in [left, *path, right]]
                        if any(u - v > 0.12 * width for u, v in zip(along, along[1:])):
                            flag("X_POINT_ORDER", name, "reversal along corner axis",
                                 "verify IDs from left corner to right and back")
                            break
                    else:
                        if all(orientation(a, b, coords[u]) - orientation(a, b, coords[v]) > 0.002 * width
                               for u, v in zip(upper, bottom)):
                            flag("X_POINT_ORDER", name, "upper and lower arcs reversed",
                                 "verify upper contour IDs along the image-oriented axis")
            if outer and (key, "moitrong") not in dupes:
                inner = clusters.get("moitrong", {})
                for i, point in sorted(inner.items()):
                    if i in ctx.cfg.skeletons["moitrong"].ids and not in_or_near_polygon(point, outer, 0.012):
                        flag("X_INNER_LIP", "moitrong", "visible point outside outer lip",
                             "verify lip containment with face-scale tolerance", point_id=i)
        return issues


EXTENSION = GeometryChecker()
