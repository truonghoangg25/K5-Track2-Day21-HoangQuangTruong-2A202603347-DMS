"""Local G03 export hygiene, normalized coverage and review comparison."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from defusedxml import ElementTree as safe_xml
from xml.etree import ElementTree as xml

from dms_lab.cvat_adapter import parse_xml, read_export_files
from dms_lab.manifests import load_manifest
from dms_lab.report import ISSUE_COLS
from dms_lab.schema import STATE_GROUPS

CLIPS = {"g03-c1", "g03-c2", "g03-c3"}


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def expected(manifest_dir, overlap, *, clip=None):
    if clip is not None and (clip != "g03-c2" or overlap):
        raise ValueError("Member B clip scope accepts c2 main only; use --replica 2 for c1-r2")
    man = load_manifest(manifest_dir)
    if man.errors:
        raise ValueError("invalid G03 manifest")
    clips = {"g03-c1"} if overlap else {clip} if clip is not None else CLIPS
    suffix = "-r2" if overlap else ""
    tasks = {}
    images = {}
    for clip in sorted(clips):
        if int(man.clips[clip]["frame_count"]) != 480:
            raise ValueError(f"{clip} does not have 480 frames in manifest")
        tasks[f"day21-g03-state-{clip}{suffix}"] = ("video", 480, set())
        anchors = [r for r in man.frame_map if r.get("image_name") and
                   (r["clip_id"] == clip or (not overlap and r["clip_id"] == clip + "r"))]
        names = {r["image_name"] for r in anchors}
        if len(names) != (3 if overlap else 4):
            raise ValueError(f"{clip}: unexpected anchor count")
        tasks[f"day21-g03-landmark-{clip}{suffix}"] = ("images", len(names), names)
        images.update({r["image_name"]: (r["clip_id"], r["source_frame"]) for r in anchors})
    return tasks, clips, images


def cleaned_archive(path, spec, *, strip_live_ids=False):
    with ZipFile(path) as z:
        members = z.infolist()
        if len(members) != 1 or members[0].filename != "annotations.xml":
            raise ValueError(f"{path.name}: expected only annotations.xml")
    [(name, raw)] = read_export_files(path)
    doc = safe_xml.fromstring(raw, forbid_dtd=True)
    if doc.find(".//synthetic_fixture") is not None:
        raise ValueError(f"{path.name}: fixture marker detected")
    task_meta = doc.find("./meta/task")
    if task_meta is None or doc.find("./meta/job") is not None:
        raise ValueError(f"{path.name}: expected a task-level export")
    pe = parse_xml(name, raw)
    kind, size, names = spec
    if (pe.task_name != path.stem or pe.job_id is not None or pe.kind != kind or pe.size != size
            or len(pe.images) != len(names) or {Path(im.name).name for im in pe.images} != names):
        raise ValueError(f"{path.name}: wrong task, frame count or anchor mapping")
    if kind == "video":
        if len(pe.tracks) != 1 or pe.tracks[0].label != "face_state":
            raise ValueError(f"{path.name}: expected one annotated drv-g03 driver track")
        boxes = pe.tracks[0].boxes
        # Some exporters omit immutable attributes on outside keyframes. A value that
        # is present there must still agree with the driver identity of observed boxes.
        observed = [box for box in boxes if not box.outside]
        for key, value in (("driver_id", "drv-g03"), ("role", "driver")):
            if (not observed or any(box.attrs.get(key) != value for box in observed)
                    or any(box.attrs.get(key) not in (None, "", value) for box in boxes)):
                raise ValueError(f"{path.name}: expected one annotated drv-g03 driver track")
    # True copies can still contain flagged landmarks. Preserve their annotations for BEFORE review.
    if kind == "images" and any(not im.shapes for im in pe.images):
        raise ValueError(f"{path.name}: an anchor has no annotation")
    meta = doc.find("meta")
    for parent in meta.iter():
        for child in list(parent):
            if child.tag in {"owner", "assignee"}:
                parent.remove(child)
    if strip_live_ids:
        for node in task_meta.findall("id") + task_meta.findall("bugtracker"):
            task_meta.remove(node)
        for segment in task_meta.findall("./segments/segment"):
            for node in segment.findall("id") + segment.findall("url"):
                segment.remove(node)
    clean = xml.tostring(doc, encoding="utf-8", xml_declaration=True)
    reparsed = safe_xml.fromstring(clean, forbid_dtd=True)
    original = safe_xml.fromstring(raw, forbid_dtd=True)
    annotations = lambda tree: [xml.tostring(node) for node in tree if node.tag != "meta"]
    if annotations(original) != annotations(reparsed):
        raise ValueError(f"{path.name}: annotation payload changed during sanitation")
    return clean


def sanitize(src, dst, tasks, *, strip_live_ids=False):
    files = {p.stem: p for p in src.iterdir() if p.is_file() and not p.is_symlink() and p.suffix == ".zip"}
    if set(files) != set(tasks) or len(list(src.iterdir())) != len(tasks):
        raise ValueError(f"expected exact task ZIP set; missing={sorted(tasks.keys() - files.keys())}, extra={sorted(files.keys() - tasks.keys())}")
    ready = {key: cleaned_archive(path, tasks[key], strip_live_ids=strip_live_ids)
             for key, path in files.items()}
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.mkdir(exist_ok=False)
    hashes = {}
    for key, blob in sorted(ready.items()):
        out = dst / files[key].name
        with ZipFile(out, "x", ZIP_DEFLATED, compresslevel=6) as z:
            z.writestr("annotations.xml", blob)
        hashes[out.name] = {"raw_sha256": hashlib.sha256(files[key].read_bytes()).hexdigest(),
                            "clean_sha256": hashlib.sha256(out.read_bytes()).hexdigest()}
    write_json(dst.with_name(dst.name + ".sha256.json"), hashes)
    return hashes


def coverage(folder, clips, names):
    states, points, faces = (read(folder / f"{table}.csv") for table in ("states", "landmarks", "faces"))
    want_states = Counter((clip, str(frame)) for clip in clips for frame in range(480))
    want_points = Counter((im, str(i)) for im in names for i in range(50))
    correct_image = lambda row: names.get(row["image_name"]) == (row["clip_id"], row["source_frame"])
    state_keys = Counter((r["clip_id"], r["task_frame"]) for r in states)
    point_keys = Counter((r["image_name"], r["point_id"]) for r in points if correct_image(r))
    face_keys = Counter(r["image_name"] for r in faces if correct_image(r))
    observed = Counter(r["obs"] for r in states)
    report = {
        "frames_expected": sum(want_states.values()), "frames_normalized": len(states),
        "frames_by_observation": observed, "images_expected": len(names), "face_rows": len(faces),
        "points_expected": sum(want_points.values()), "points_normalized": len(points),
        "frame_keys_ok": state_keys == want_states and all(r["source_frame"] == r["task_frame"] and
                    r["driver_id"] == "drv-g03" for r in states),
        "face_keys_ok": len(faces) == len(names) and face_keys == Counter({im: 1 for im in names}),
        "point_keys_ok": len(points) == len(want_points) and point_keys == want_points,
        "state_export_covered": not any(observed.get(code) for code in ("not_exported", "no_track", "deleted")),
    }
    report["pass"] = all(report[k] for k in ("frame_keys_ok", "face_keys_ok", "point_keys_ok", "state_export_covered"))
    return report


def diff(before, after):
    def indexed(folder):
        return {r["issue_id"]: r for r in read(folder / "issues.csv")}
    a, b = indexed(before), indexed(after)
    def counts(folder):
        s = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        return {"flags": s["flags_total"], "severity": s["by_severity"], "units_checked": s["units_checked"]}
    return dict(resolved=sorted(a.keys() - b.keys()), new=sorted(b.keys() - a.keys()),
                remaining=sorted(a.keys() & b.keys()), before=counts(before), after=counts(after))


def disagreements(ref, pred, points):
    fields = [*STATE_GROUPS, "eyes_closed_event", "yawn_event", "phone_event", "obs"]
    for name, keys, attrs in (
        ("states", ("clip_id", "source_frame"), fields),
        ("landmarks", ("clip_id", "source_frame", "image_name", "point_id"), ("visibility", "x", "y")),
    ):
        a = {tuple(r[k] for k in keys): r for r in read(ref / f"{name}.csv")}
        b = {tuple(r[k] for k in keys): r for r in read(pred / f"{name}.csv")}
        for key in sorted(a.keys() & b.keys()):
            r, s = a[key], b[key]
            if name == "landmarks" and r["image_name"] not in points:
                continue
            for attr in attrs:
                if r[attr] != s[attr]:
                    yield {**dict(zip(keys, key)), "field": attr, "after": r[attr], "overlap": s[attr],
                           "decision": "", "evidence_ref": "", "reviewer": ""}
    def events(folder):
        return {(r["clip_id"], r["event"], r["start"], r["end"]) for r in read(folder / "events.csv")
                if r.get("status") != "pending" and r.get("clip_id") == "g03-c1"}
    a, b = events(ref), events(pred)
    for clip, event, lo, hi in sorted(a ^ b):
        yield dict(clip_id=clip, source_frame=lo, field=event,
                   after=f"{lo}..{hi}" if (clip, event, lo, hi) in a else "",
                   overlap=f"{lo}..{hi}" if (clip, event, lo, hi) in b else "")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", type=Path, default=Path("data/manifests"))
    p.add_argument("--replica", type=int, choices=(1, 2), default=1)
    p.add_argument("--clip", choices=("g03-c2",), help="scope sanitize/coverage to Member B main c2")
    subs = p.add_subparsers(dest="cmd", required=True)
    for name in ("sanitize", "coverage", "review-log"):
        sub = subs.add_parser(name)
        sub.add_argument("input", type=Path)
        if name != "coverage":
            sub.add_argument("out", type=Path)
        if name == "sanitize":
            sub.add_argument("--strip-live-ids", action="store_true",
                             help="drop server task/segment IDs and job URLs for the submission copy")
    for name in ("diff", "disagreements"):
        sub = subs.add_parser(name)
        sub.add_argument("before", type=Path)
        sub.add_argument("after", type=Path)
        sub.add_argument("out", type=Path)
    a = p.parse_args()
    if a.clip and (a.replica != 1 or a.cmd not in {"sanitize", "coverage"}):
        p.error("--clip is supported for main c2 sanitize/coverage")
    if a.cmd == "review-log":
        rows = read(a.input)
        for row in rows:
            row.update(checker_ref=row.get("evidence_ref", ""), evidence_ref="", reviewer="", decision="", status="open")
        write(a.out, [*ISSUE_COLS, "checker_ref"], rows)
        return 0
    if a.cmd == "diff":
        write_json(a.out, diff(a.before, a.after))
        return 0
    tasks, clips, images = expected(a.manifest, a.replica == 2 or a.cmd == "disagreements", clip=a.clip)
    if a.cmd == "sanitize":
        hashes = sanitize(a.input, a.out, tasks, strip_live_ids=a.strip_live_ids)
        print(f"{len(hashes)} annotations-only ZIPs, raw and clean SHA-256 recorded")
    if a.cmd == "coverage":
        result = coverage(a.input, clips, images)
        print(json.dumps(result, indent=2))
        return 0 if result["pass"] else 2
    if a.cmd == "disagreements":
        if not coverage(a.after, clips, images)["pass"]:
            raise ValueError("overlap coverage is incomplete")
        write(a.out, ("clip_id", "source_frame", "image_name", "point_id", "field", "after", "overlap",
                      "decision", "evidence_ref", "reviewer"), disagreements(a.before, a.after, images))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
