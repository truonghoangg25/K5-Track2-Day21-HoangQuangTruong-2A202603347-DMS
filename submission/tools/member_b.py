"""Prepare just Member B's G03 tasks and validate the manual timing record."""

import argparse
import json
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path

from dms_lab.config import load_config
from dms_lab.cvat_api import CvatClient, CvatError, job_url
from dms_lab.cvat_labels import skeleton_labels, state_labels
from dms_lab.manifests import load_manifest
from dms_lab.normalize import NormalizeError, run_normalize
from dms_lab.tasks import plan_member_tasks
from submission.tools.cvat_verify import label_schema, verify_mapping
from submission.tools.qc_support import coverage, expected, sanitize, write_json

TICK = timedelta(milliseconds=1)
HOST = "http://localhost:8080"
PREFIX = "day21-g03"
PHASES = ("state", "landmark")
TIMER_FIELDS = {"schema": 1, "group": "G03", "member": "B", "clip": "g03-c1-r2", "mode": "manual"}


def verified_tasks(client, cfg, manifests, prepared):
    client.me()
    plans = [plan_member_tasks(cfg, manifests, prepared, "c1", 2),
             plan_member_tasks(cfg, manifests, prepared, "c2", 1)]
    if any(p["prefix"] != PREFIX or p["missing_files"] for p in plans):
        raise ValueError("Member B task plans have missing media or incorrect scope")
    man = load_manifest(manifests)
    record = json.loads((manifests / "tasks.json").read_text(encoding="utf-8"))
    if record["prefix"] != PREFIX or record["host"].rstrip("/") != HOST:
        raise ValueError("Expected the local G03 task manifest")
    recorded = {task["name"]: task for task in record["tasks"]}
    schemas = {"state": label_schema(state_labels(cfg)), "landmark": label_schema(skeleton_labels(cfg))}
    projects = {}
    for kind in PHASES:
        name = f"{PREFIX}-{kind}"
        found = client.find_projects(name)
        if len(found) != 1 or label_schema(client.project_labels(found[0]["id"])) != schemas[kind]:
            raise ValueError(f"{name}: project or schema mismatch")
        projects[name] = found[0]["id"]
    out = []
    for plan in plans:
        for spec in plan["tasks"]:
            name, kind = spec["name"], spec["type"]
            found = client.find_tasks(name)
            if len(found) != 1 or name not in recorded:
                raise ValueError(f"{name}: missing or duplicate task; review the dry-run")
            live = found[0]
            if live["id"] != recorded[name]["task_id"] or live.get("project_id") != projects[spec["project"]]:
                raise ValueError(f"{name}: local task ID or live project differs")
            if label_schema(client.task_labels(live["id"])) != schemas[kind]:
                raise ValueError(f"{name}: task schema differs")
            out.append(verify_mapping(client, live, spec, man))
    if len(out) != 4:
        raise ValueError("Expected four Member B tasks")
    manual = {item["type"]: item for item in out if item["replica"] == 2}
    state, landmark = (manual[k] for k in PHASES)
    if state["size"] != 480 or landmark["size"] != 3 or any(
            not name.startswith("g03-c1_f") or not name.endswith(".png") for name in landmark["frame_names"]):
        raise ValueError("Manual overlap requires 480 frames and three original synthetic anchors")
    links = {}
    for kind, item in manual.items():
        job = next(j for j in item["jobs"] if j["start"] <= 0 <= j["stop"])
        links[kind] = job_url(HOST, item["task_id"], job["id"], 0)
    return {"prefix": PREFIX, "host": HOST, "tasks": out}, links


def check_timer(record):
    if any(record.get(k) != v for k, v in TIMER_FIELDS.items()) or set(record["stages"]) != set(PHASES):
        raise ValueError("Expected the Member B c1-r2 manual timer log")
    spans, totals = [], {}
    for name in PHASES:
        stage = record["stages"][name]
        phase = "ready"
        start = previous = None
        total = 0
        for event in stage["events"]:
            raw = event["at_utc"]
            if not raw.endswith("Z"):
                raise ValueError(f"{name}: timestamp must use UTC")
            ts = datetime.fromisoformat(raw[:-1] + "+00:00")
            if previous is not None and ts < previous:
                raise ValueError(f"{name}: timestamps are out of order")
            action = event["action"]
            previous = ts
            if (phase, action) in {("ready", "start"), ("paused", "resume")}:
                phase, start = "running", ts
            elif phase == "running" and action in {"pause", "finish"}:
                total += (ts - start) // TICK
                spans.append((start, ts, name))
                phase, start = ("paused" if action == "pause" else "finished"), None
            elif (phase, action) == ("paused", "finish"):
                phase = "finished"
            else:
                raise ValueError(f"{name}: invalid timing event order")
        if phase != "finished" or total <= 0 or stage["active_ms"] != total:
            raise ValueError(f"{name}: timer log incomplete or total does not match events")
        totals[name] = total
    spans.sort()
    if any(b[0] < a[1] for a, b in zip(spans, spans[1:])) or sum(totals.values()) != record["active_total_ms"]:
        raise ValueError("Manual sessions overlap or total does not match the phases")
    return totals


def seal_overlap(raw, timing, manifest, out):
    timer_bytes = timing.read_bytes()
    totals = check_timer(json.loads(timer_bytes))
    required, clips, images = expected(manifest, True)
    out.mkdir(parents=True, exist_ok=False)
    clean = out / "overlap"
    receipts = sanitize(raw, clean, required, strip_live_ids=True)
    normalized = out / "normalized"
    result = run_normalize(clean, normalized, load_config(), manifest_dir=manifest)
    measured = coverage(normalized, clips, images)
    write_json(out / "coverage.json", measured)
    if result.blocked or not measured["pass"]:
        raise ValueError("manual overlap lacks required coverage; no seal created")
    write_json(out / "manual-seal.json", {
        "scope": "G03 Member B independent c1-r2",
        "sealed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "timing_sha256": sha256(timer_bytes).hexdigest(),
        "active_ms": totals,
        "exports": receipts,
    })


def main():
    p = argparse.ArgumentParser(description=__doc__)
    ops = p.add_subparsers(dest="cmd", required=True)
    setup = ops.add_parser("prepare", help="verify four tasks and generate the manual timer, without writing CVAT")
    setup.add_argument("--manifest", default=Path("data/manifests"), type=Path)
    setup.add_argument("--prepared", default=Path("data/prepared"), type=Path)
    setup.add_argument("--out", required=True, type=Path)
    check = ops.add_parser("check-timer")
    check.add_argument("log", type=Path)
    seal = ops.add_parser("seal-overlap", help="validate and hash the completed manual c1-r2 export")
    seal.add_argument("--raw", required=True, type=Path)
    seal.add_argument("--timing", required=True, type=Path)
    seal.add_argument("--manifest", default=Path("data/manifests"), type=Path)
    seal.add_argument("--out", required=True, type=Path)
    seal.add_argument("--manual-reviewed", action="store_true", required=True,
                      help="affirm both jobs were manually completed before viewing original c1")
    args = p.parse_args()
    try:
        if args.cmd == "check-timer":
            sums = check_timer(json.loads(args.log.read_text(encoding="utf-8")))
            print(json.dumps(sums))
            return
        if args.cmd == "seal-overlap":
            seal_overlap(args.raw, args.timing, args.manifest, args.out)
            print("Independent c1-r2 sealed with coverage and two ZIP hashes")
            return
        client = CvatClient(host=HOST, timeout=30)
        client.s.trust_env = False
        manifest, links = verified_tasks(client, load_config(), args.manifest, args.prepared)
        template = Path(__file__).with_name("manual_timer.html").read_text(encoding="utf-8")
        args.out.mkdir(parents=True, exist_ok=False)
        write_json(args.out / "tasks.json", manifest)
        (args.out / "manual_timer.html").write_text(template.replace("TASK_LINKS", json.dumps(links)), encoding="utf-8")
        print("Verified 4/4 Member B tasks. Local timer prepared for c1-r2.")
    except CvatError:
        p.exit(2, "Member B task verification failed on the local CVAT API. Check preflight.\n")
    except (KeyError, NormalizeError, OSError, ValueError) as error:
        p.exit(2, f"Member B verification blocked: {error}\n")


if __name__ == "__main__":
    main()
