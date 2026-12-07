"""Verify exact G03 task names, label schemas, media mappings and local job links using GETs."""

import argparse
import json
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from defusedxml import ElementTree as xml

from dms_lab.config import load_config
from dms_lab.cvat_api import CvatClient, CvatError, load_credentials
from dms_lab.cvat_labels import skeleton_labels, state_labels
from dms_lab.manifests import ManifestError, load_manifest
from dms_lab.tasks import plan_member_tasks, verify_task_media


def local_host(value):
    host = urlsplit(value)
    if (host.scheme not in {"http", "https"} or host.hostname not in {"localhost", "127.0.0.1", "::1"}
            or host.username is not None or host.password is not None or host.path not in {"", "/"}
            or host.query or host.fragment):
        raise ValueError("CVAT_HOST must be a loopback origin")
    return value.rstrip("/")


def svg_topology(label):
    root = xml.fromstring(f"<svg>{label['svg']}</svg>", forbid_dtd=True)
    ids = {str(point["id"]): point["name"] for point in label["sublabels"] if "id" in point}
    nodes = {}
    for node in root.iter("circle"):
        name = node.get("data-label-name") or ids[node.attrib["data-label-id"]]
        key = node.attrib["data-node-id"]
        if key in nodes:
            raise ValueError(f"{label['name']}: repeated skeleton node")
        nodes[key] = name
    edges = Counter(tuple(sorted((nodes[line.attrib["data-node-from"]], nodes[line.attrib["data-node-to"]])))
                    for line in root.iter("line") if line.get("data-type") == "edge")
    return tuple(nodes[k] for k in sorted(nodes, key=int)), edges


def label_schema(labels):
    result = {}
    for label in labels:
        name = label["name"]
        if name in result:
            raise ValueError(f"repeated label {name}")
        fields = tuple(sorted((a["name"], a["input_type"], a["mutable"], a["default_value"], tuple(a["values"]))
                              for a in label.get("attributes", [])))
        children = label.get("sublabels") or []
        result[name] = (label["type"], fields, label_schema(children),
                        svg_topology(label) if label["type"] == "skeleton" else None)
    return result


def job_mapping(jobs, size, name):
    jobs = sorted((j for j in jobs if j["type"] == "annotation"), key=lambda j: j["start_frame"])
    covered = set()
    for j in jobs:
        lo, hi = j["start_frame"], j["stop_frame"]
        if not 0 <= lo <= hi < size:
            raise ValueError(f"{name}: job frame range out of bounds")
        covered.update(range(lo, hi + 1))
    if covered != set(range(size)) or len({j["id"] for j in jobs}) != len(jobs):
        raise ValueError(f"{name}: incomplete or ambiguous job coverage")
    return [{"id": j["id"], "start": j["start_frame"], "stop": j["stop_frame"], "type": j["type"]} for j in jobs]


def verify_mapping(client, task, spec, man):
    name, task_id = spec["name"], task["id"]
    video = spec["type"] == "state"
    size = int(man.clips[spec["clip_id"]]["frame_count"]) if video else len(spec["files"])
    meta = client.task_meta(task_id)
    if (task["size"] != size or meta["size"] != size
            or meta["start_frame"] != 0 or meta["stop_frame"] != size - 1
            or meta["frame_filter"].strip() not in {"", "step=1"}
            or meta["deleted_frames"] or meta.get("included_frames") not in (None, list(range(size)))
            or meta.get("cloud_storage_id") is not None):
        raise ValueError(f"{name}: size, source-frame range or media storage differs from the G03 task plan")
    frames = meta.get("frames") or []
    if video:
        clip = man.clips[spec["clip_id"]]
        width, height = int(clip["width"]), int(clip["height"])
        if len(frames) not in (1, size) or any((f["width"], f["height"]) != (width, height) for f in frames):
            raise ValueError(f"{name}: missing video metadata or incorrect dimensions")
    else:
        by_name = man.anchor_by_image()
        for f in frames:
            if f["name"] not in by_name:
                raise ValueError(f"{name}: image outside the G03 frame map")
            clip = man.clips[by_name[f["name"]]["clip_id"]]
            if (f["width"], f["height"]) != (int(clip["width"]), int(clip["height"])):
                raise ValueError(f"{name}: incorrect image dimensions")
    try:
        verify_task_media(client, task, spec)
    except CvatError as exc:
        raise ValueError(f"{name}: media comparison failed or the sample could not be read from CVAT") from exc
    return {"name": name, "clip_id": spec["clip_id"], "type": spec["type"], "replica": spec["replica"],
            "task_id": task_id, "project_id": task["project_id"], "size": size,
            "jobs": job_mapping(client.jobs(task_id), size, name),
            "frame_names": [] if video else [f["name"] for f in frames]}


def verify(client, cfg, manifest_dir, prepared, complete=False):
    host = local_host(client.host)
    client.me()
    version = client.about()["version"]
    man = load_manifest(manifest_dir)
    schemas = {"day21-g03-state": label_schema(state_labels(cfg)),
               "day21-g03-landmark": label_schema(skeleton_labels(cfg))}
    plans = [plan_member_tasks(cfg, manifest_dir, prepared, clip, replica)
             for clip, replica in (("c1", 1), ("c2", 1), ("c3", 1), ("c1", 2))]
    if any(p["prefix"] != "day21-g03" or p["missing_files"] for p in plans):
        raise ValueError("G03 plan has wrong scope or missing prepared media")
    projects = {}
    for name, schema in schemas.items():
        found = client.find_projects(name)
        if len(found) > 1:
            raise ValueError(f"{name}: multiple projects")
        if found:
            project_id = found[0]["id"]
            if label_schema(client.project_labels(project_id)) != schema:
                raise ValueError(f"{name}: live project schema differs from guideline")
            projects[name] = project_id
    tasks = []
    missing = []
    empty = []
    for plan in plans:
        for spec in plan["tasks"]:
            name, project = spec["name"], spec["project"]
            found = client.find_tasks(name)
            if not found:
                missing.append(name)
                continue
            if len(found) != 1 or project not in projects or found[0].get("project_id") != projects[project]:
                raise ValueError(f"{name}: ambiguous task or incorrect project")
            live = found[0]
            if label_schema(client.task_labels(live["id"])) != schemas[project]:
                raise ValueError(f"{name}: live task schema differs from guideline")
            if not live["size"]:
                empty.append(name)
            else:
                tasks.append(verify_mapping(client, live, spec, man))
    ids = [t["task_id"] for t in tasks]
    if len(ids) != len(set(ids)) or len(tasks) + len(missing) + len(empty) != 8:
        raise ValueError("unexpected G03 task set")
    if complete and (missing or empty):
        raise ValueError(f"{len(missing)} expected G03 tasks missing, {len(empty)} empty")
    return {"prefix": "day21-g03", "host": host, "server_version": version, "projects": projects,
            "tasks": tasks, "missing": missing, "empty": empty}


def verify_local_record(path, actual):
    record = json.loads(path.read_text(encoding="utf-8"))
    if record["prefix"] != actual["prefix"] or local_host(record["host"]) != actual["host"]:
        raise ValueError("tasks.json belongs to another scope or CVAT origin")
    expected = {task["name"]: task for task in actual["tasks"]}
    stored = {task["name"]: task for task in record["tasks"]}
    if stored.keys() != expected.keys() or len(stored) != len(record["tasks"]):
        raise ValueError("tasks.json has a different or duplicate task set")
    for name, live in expected.items():
        wanted = {**live, "jobs": sorted(live["jobs"], key=lambda j: j["id"])}
        saved = {key: stored[name][key] for key in live}
        saved["jobs"] = sorted(saved["jobs"], key=lambda j: j["id"])
        if saved != wanted:
            raise ValueError(f"{name}: local task, image or job mapping differs from CVAT")

    man = load_manifest(path.parent, require_assignments=True)
    if man.errors:
        raise ValueError("invalid local frame manifest")
    want_jobs = set()
    anchors = man.anchor_by_image()
    for task in actual["tasks"]:
        clip, kind, replica, tid = (task[k] for k in ("clip_id", "type", "replica", "task_id"))
        want_jobs.update((clip, kind, str(replica), str(tid), str(j["id"])) for j in task["jobs"])
        if replica != 1:
            continue
        rows = man.video_rows(clip) if kind == "state" else [anchors[name] for name in task["frame_names"]]
        if len(rows) != task["size"] or any(row["task_id"] != str(tid) or int(row["task_frame"]) != index
                                            for index, row in enumerate(rows)):
            raise ValueError(f"{task['name']}: frame_map.csv differs from CVAT")
        if kind == "state" and any(int(row["source_frame"]) != i for i, row in enumerate(rows)):
            raise ValueError(f"{task['name']}: source and task video frames disagree")
    keys = ("clip_id", "task_type", "replica", "task_id", "job_id")
    got_jobs = {tuple(row[key] for key in keys) for row in man.assignments if row["group_id"] == "g03"}
    if got_jobs != want_jobs or len(man.assignments) != len(want_jobs):
        raise ValueError("assignments.csv job mapping differs from CVAT")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path("data/manifests"))
    parser.add_argument("--prepared", type=Path, default=Path("data/prepared"))
    parser.add_argument("--complete", action="store_true", help="require all eight tasks and a matching tasks.json")
    parser.add_argument("--out", type=Path, required=True, help="new local JSON report, kept out of Git")
    args = parser.parse_args()
    try:
        host = local_host(load_credentials()["CVAT_HOST"])
        client = CvatClient(host=host)
        client.s.trust_env = False
        result = verify(client, load_config(), args.manifest, args.prepared, args.complete)
        if args.complete:
            verify_local_record(args.manifest / "tasks.json", result)
    except CvatError:
        parser.exit(2, "CVAT verification blocked. Check local API authentication or the CVAT server.\n")
    except (KeyError, ManifestError, OSError, ValueError) as exc:
        parser.exit(2, f"G03 verification blocked: {exc}\n")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"CVAT auth PASS. CVAT {result['server_version']}: {len(result['tasks'])} verified, "
          f"{len(result['missing'])} missing, {len(result['empty'])} empty.")


if __name__ == "__main__":
    main()
