"""Export, sanitize and verify genuine G03 Member B annotations from local CVAT."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from dms_lab.base_checks import run_checks
from dms_lab.cli_helpers import write_check_outputs
from dms_lab.config import load_config
from dms_lab.cvat_api import CvatClient, load_credentials
from dms_lab.normalize import run_normalize
from dms_lab.tasks import export_all
from submission.tools.cvat_verify import local_host
from submission.tools.qc_support import coverage, expected, sanitize, write_json

MANIFESTS = Path("data/manifests")
VERIFIED_TASKS = Path("work/member-b/verified")
AI_WORK = Path("work/member-b-ai")
HANDOVER = AI_WORK / "handover/member2"


def export_stage(stage):
    overlap = stage == "overlap"
    required, clips, images = expected(MANIFESTS, overlap, clip=None if overlap else "g03-c2")
    local = json.loads((VERIFIED_TASKS / "tasks.json").read_text(encoding="utf-8"))
    host = local_host(load_credentials()["CVAT_HOST"])
    if host != local_host(local["host"]):
        raise ValueError("CVAT host changed")
    client = CvatClient(host=host)
    replica = 2 if overlap else 1
    selected = [task for task in local["tasks"] if task["replica"] == replica]
    if len(selected) != 2 or {t["name"] for t in selected} != set(required):
        raise ValueError("scoped task manifest changed")
    workspace = AI_WORK / f"export-{stage}"
    if (HANDOVER / stage).exists() or workspace.exists():
        raise FileExistsError(f"export {stage} already started, inspect retained files")
    if stage == "after" and not (HANDOVER / "before").is_dir():
        raise FileNotFoundError("freeze BEFORE first")
    for t in selected:
        path = f"/api/tasks/{t['task_id']}"
        meta = client._req("GET", path).json()
        if meta["name"] != t["name"] or meta["size"] != t["size"]:
            raise ValueError(f"{t['name']}: live task identity or length changed")
        raw = client.get_annotations("tasks", t["task_id"])
        wanted = (1, 0) if t["type"] == "state" else (0, 8 * t["size"])
        if (len(raw["tracks"]), len(raw["shapes"])) != wanted or raw["tags"]:
            raise ValueError(f"{t['name']}: live annotation count differs from scope")
    workspace.mkdir(parents=True)
    HANDOVER.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    raw_dir = workspace / "raw"
    export_all(VERIFIED_TASKS, raw_dir, cfg, client, replica=replica)
    receipts = sanitize(raw_dir, workspace / "clean", required, strip_live_ids=True)
    normalized = workspace / "normalized"
    result = run_normalize(workspace / "clean", normalized, cfg, manifest_dir=MANIFESTS)
    measured = coverage(normalized, clips, images)
    write_json(workspace / "coverage.json", measured)
    if result.blocked or not measured["pass"]:
        raise ValueError(f"{stage}: incomplete or blocked normalized export")
    flags, ctx = run_checks(normalized, cfg)
    report = write_check_outputs(flags, ctx, workspace / "check", cfg)
    dest = HANDOVER / stage
    (workspace / "clean").rename(dest)
    (workspace / "clean.sha256.json").rename(HANDOVER / f"{stage}.sha256.json")
    if overlap:
        evidence = (AI_WORK / "draft-evidence.json").read_bytes()
        write_json(HANDOVER / "ai-overlap-seal.json", {
            "scope": "G03 Member B independent c1-r2",
            "method": "AI-assisted independent from provided source pixels",
            "manual_baseline": False,
            "sealed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "draft_evidence_sha256": hashlib.sha256(evidence).hexdigest(),
            "coverage": measured,
            "exports": receipts,
        })
    print(json.dumps({"stage": stage, "coverage": measured,
                      "flags": report["flags_total"], "by_severity": report["by_severity"]}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["overlap", "before", "after"])
    export_stage(parser.parse_args().stage)


if __name__ == "__main__":
    main()
