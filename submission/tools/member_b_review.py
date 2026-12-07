"""Prepare and summarize Member B's group review after the independent overlap is sealed."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from dms_lab.report import ISSUE_COLS
from submission.tools.qc_support import read, write, write_json

MAIN_B = {"g03-c2", "g03-c2r"}
MAIN_A = {"g03-c1", "g03-c1r", "g03-c3", "g03-c3r"}
REVIEW_STATUS = {"confirmed", "fixed", "false_positive", "unresolved"}
ISSUE_LOCATION = ("rule_id", "clip_id", "source_frame_start", "source_frame_end", "face_uid", "point_id", "field")
AUDIT_FIELDS = ("issue_id", *ISSUE_LOCATION, "identity_check", "original_status", "original_decision",
                "original_evidence_ref", "original_reviewer", "review_state", "audit_result", "audit_decision",
                "audit_evidence_ref", "audit_reviewer", "audit_reviewed_at")
NEEDED_ZIPS = {"day21-g03-state-g03-c1-r2.zip", "day21-g03-landmark-g03-c1-r2.zip"}


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def require_seal(seal_folder):
    manual = seal_folder / "manual-seal.json"
    if manual.is_file():
        seal = json.loads(manual.read_text(encoding="utf-8"))
        measured = json.loads((seal_folder / "coverage.json").read_text(encoding="utf-8"))
    else:
        seal = json.loads((seal_folder / "ai-overlap-seal.json").read_text(encoding="utf-8"))
        if (seal.get("method") != "AI-assisted independent from provided source pixels"
                or seal.get("manual_baseline") is not False):
            raise ValueError("AI-assisted overlap provenance is missing")
        measured = seal["coverage"]
    if (seal["scope"] != "G03 Member B independent c1-r2"
            or set(seal["exports"]) != NEEDED_ZIPS
            or not measured.get("pass")
            or (measured.get("frames_normalized"), measured.get("images_expected"),
                measured.get("points_normalized")) != (480, 3, 150)):
        raise ValueError("Seal or overlap coverage is incomplete")
    for title, hashes in seal["exports"].items():
        if file_hash(seal_folder / "overlap" / title) != hashes["clean_sha256"]:
            raise ValueError(f"Sealed overlap ZIP differs: {title}")


def indexed(rows, label):
    result = {}
    for row in rows:
        uid = row["issue_id"]
        if not uid or uid in result:
            raise ValueError(f"{label}: missing or repeated issue ID")
        result[uid] = row
    return result


def prepare_rows(issues, first_review):
    by_id = indexed(issues, "Group issues")
    claimed = indexed([r for r in first_review if r["clip_id"] in MAIN_A and (
                      r.get("decision", "").strip() or r.get("reviewer", "").strip()
                      or r.get("status") in REVIEW_STATUS)], "Member A decisions")
    pending_c2 = []
    for row in issues:
        if row["clip_id"] in MAIN_B:
            pending_c2.append({**row, "checker_ref": row.get("evidence_ref", ""),
                              "evidence_ref": "", "reviewer": "", "reviewed_at": "",
                              "decision": "", "status": "open"})
    audit = []
    for uid, row in claimed.items():
        flag = by_id.get(uid)
        matches = flag is not None and all(flag.get(k, "") == row.get(k, "") for k in ISSUE_LOCATION)
        evidence_ready = bool(row.get("evidence_ref", "").strip() and row.get("decision", "").strip()
                              and row.get("status") in REVIEW_STATUS)
        audit.append({"issue_id": uid, **{k: row.get(k, "") for k in ISSUE_LOCATION},
                      "identity_check": "matched" if matches else "needs_verification",
                      **{f"original_{k}": row.get(k, "") for k in ("status", "decision", "evidence_ref", "reviewer")},
                      "review_state": "pending" if matches and evidence_ready else "needs_verification"})
    return pending_c2, audit


def review_counts(c2, audit):
    indexed(c2, "c2 review")
    indexed(audit, "Member A audit")
    statuses = Counter(r["status"] for r in c2 if r["status"] in REVIEW_STATUS and
                       all(r.get(k, "").strip() for k in ("decision", "evidence_ref", "reviewer", "reviewed_at")))
    results = Counter(r["audit_result"] for r in audit if r.get("audit_result") in {"agree", "change", "unresolved"}
                      and (r["audit_result"] != "agree" or r.get("identity_check") == "matched")
                      and all(r.get(k, "").strip() for k in ("audit_decision", "audit_evidence_ref",
                                                            "audit_reviewer", "audit_reviewed_at")))
    return {"c2_flags": len(c2), "c2_reviewed": sum(statuses.values()), "c2_unresolved": statuses["unresolved"],
            "a_expected": 13, "a_received": len(audit), "a_reviewed": sum(results.values()),
            "a_agreed": results["agree"], "a_needs_change": results["change"], "a_unresolved": results["unresolved"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    ops = parser.add_subparsers(dest="action", required=True)
    prep = ops.add_parser("prepare")
    prep.add_argument("--seal", required=True, type=Path)
    prep.add_argument("--issues", required=True, type=Path)
    prep.add_argument("--a-review", required=True, type=Path)
    prep.add_argument("--out", required=True, type=Path)
    report = ops.add_parser("summary")
    report.add_argument("--review", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            require_seal(args.seal)
            c2, audit = prepare_rows(read(args.issues), read(args.a_review))
            args.out.mkdir(parents=True, exist_ok=False)
            write(args.out / "review-c2.csv", [*ISSUE_COLS, "checker_ref", "reviewed_at"], c2)
            write(args.out / "audit-c1-c3.csv", AUDIT_FIELDS, audit)
            write_json(args.out / "inputs.json", {"issues_sha256": file_hash(args.issues),
                                                 "original_a_review_sha256": file_hash(args.a_review)})
        else:
            c2, audit = (read(args.review / name) for name in ("review-c2.csv", "audit-c1-c3.csv"))
        print(json.dumps(review_counts(c2, audit), indent=2))
    except (KeyError, OSError, ValueError) as exc:
        parser.exit(2, f"Member B review blocked: {exc}\n")


if __name__ == "__main__":
    main()
