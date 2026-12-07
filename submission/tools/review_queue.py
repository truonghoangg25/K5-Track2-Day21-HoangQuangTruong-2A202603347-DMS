"""Build a local review page from prelabels, baseline flags, or both."""

import argparse
import csv
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from dms_lab.config import load_config
from dms_lab.manifests import load_manifest


def local_tasks(path):
    if path is None:
        return {}
    manifest = json.loads(path.read_text(encoding="utf-8"))
    host = urlsplit(manifest["host"])
    if (host.scheme not in {"http", "https"} or host.hostname not in {"localhost", "127.0.0.1", "::1"}
            or host.username or host.password or host.path not in {"", "/"} or host.query or host.fragment
            or manifest.get("prefix") != "day21-g03"):
        raise ValueError("expected a local G03 task manifest")
    return {f"{t['type']}:{t['clip_id']}": {"host": manifest["host"].rstrip("/"), "id": int(t["task_id"]),
                                          "frames": t.get("frame_names", []), "jobs": t["jobs"]}
            for t in manifest["tasks"] if int(t["replica"]) == 1 and t["name"].startswith("day21-g03-")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proposals", type=Path)
    parser.add_argument("--issues", type=Path, help="issues.csv or review_log.csv")
    parser.add_argument("--tasks", type=Path, help="verified local G03 tasks.json; issue IDs from other servers are ignored")
    parser.add_argument("--manifest", type=Path, default=Path("data/manifests"))
    parser.add_argument("--media", type=Path, default=Path("data/prepared"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not args.proposals and not args.issues:
        parser.error("provide --proposals or --issues")
    proposals = json.loads(args.proposals.read_text(encoding="utf-8")) if args.proposals else {}
    if proposals and proposals.get("status") != "PRELABEL_NOT_REVIEWED":
        parser.error("expected an unreviewed proposal sidecar")
    man = load_manifest(args.manifest)
    if man.errors:
        parser.error("invalid manifest")
    issues = []
    if args.issues:
        with args.issues.open(encoding="utf-8", newline="") as f:
            issues = list(csv.DictReader(f))
    imgs = {f"{r['clip_id']}:{r['source_frame']}": r["image_name"] for r in man.frame_map if r.get("image_name")}
    rows = []
    for r in proposals.get("queue", []):
        rows.append({"clip": r["clip"], "frame": r["start"], "end": r["end"], "id": "",
                     "status": r["status"], "rule": r["reason"], "severity": "proposal"})
    for r in issues:
        frame = r["source_frame_start"]
        checker_ref = r.get("checker_ref") or r.get("evidence_ref", "")
        evidence = r.get("evidence_ref") or checker_ref
        image = next((img for key, img in imgs.items() if key.startswith(r["clip_id"] + ":")
                      and img in checker_ref), "")
        if not image and (r.get("face_uid") or r.get("point_id") or r["clip_id"].endswith("r")):
            image = imgs.get(f"{r['clip_id']}:{frame}", "")
        rows.append({"clip": r["clip_id"], "frame": int(frame) if frame.isdigit() else None,
                     "end": r.get("source_frame_end", ""), "rule": r["rule_id"], "id": r["issue_id"],
                     "severity": r["severity"], "status": r.get("status") or "open",
                     "image": image, "evidence": evidence})
    media = os.path.relpath(args.media.resolve(), args.out.resolve().parent)
    target_faces = {"g03-c1r": (740, 800, 460), "g03-c2r": (370, 442, 286), "g03-c3r": (296, 393, 247)}
    real = [dict(clip=cid, image=imgs[f"{cid}:0"], center=[x, y], width=w)
            for cid, (x, y, w) in target_faces.items() if f"{cid}:0" in imgs]
    ids = {name: shape.ids for name, shape in load_config().skeletons.items()}
    payload = json.dumps(dict(rows=rows, clips=proposals.get("clips", {}), anchors=proposals.get("anchors", []),
                              tasks=local_tasks(args.tasks), media=media, real=real, ids=ids), ensure_ascii=False).replace("<", "\\u003c")
    template = Path(__file__).with_name("review_queue.html").read_text(encoding="utf-8")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as f:
        f.write(template.replace("JSON_PAYLOAD", payload))
    print(f"{len(rows)} entries -> {args.out}")


if __name__ == "__main__":
    main()
