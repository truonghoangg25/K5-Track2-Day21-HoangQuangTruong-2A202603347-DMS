import hashlib
import json

import pytest

from submission.tools.member_b_review import NEEDED_ZIPS, prepare_rows, require_seal, review_counts


def flag(clip, uid, frame, **review):
    return {"clip_id": clip, "issue_id": uid, "rule_id": "REVIEW_FLAG", "source_frame_start": str(frame),
            "evidence_ref": "checker-ref", **review}


def test_prepare_preserves_original_decision_and_separates_c2():
    a = flag("g03-c1", "a", 12, status="confirmed", decision="manual decision", reviewer="A")
    c2r = flag("g03-c2r", "b", 0)
    issues = [flag("g03-c1", "a", 13), c2r]
    c2, audit = prepare_rows(issues, [a, c2r])
    assert audit[0]["original_decision"] == "manual decision"
    assert audit[0]["identity_check"] == audit[0]["review_state"] == "needs_verification"
    assert c2[0]["checker_ref"] == "checker-ref" and c2[0]["status"] == "open"
    assert review_counts(c2, audit)["a_reviewed"] == 0


def test_complete_audit_requires_evidence_and_manual_reviewer_fields():
    row = {"issue_id": "audit", "audit_result": "change", "audit_decision": "frame mismatch",
           "audit_evidence_ref": "checked source", "audit_reviewer": "B"}
    assert review_counts([], [row])["a_needs_change"] == 0
    row["audit_reviewed_at"] = "2026-01-01T00:00:00Z"
    assert review_counts([], [row])["a_needs_change"] == 1


def test_seal_required_before_reading_member_a_inputs(tmp_path):
    with pytest.raises(FileNotFoundError):
        require_seal(tmp_path)


def test_ai_seal_checks_coverage_and_zip_hashes(tmp_path):
    overlap = tmp_path / "overlap"
    overlap.mkdir()
    exports = {}
    for filename in NEEDED_ZIPS:
        content = filename.encode()
        (overlap / filename).write_bytes(content)
        exports[filename] = {"clean_sha256": hashlib.sha256(content).hexdigest()}
    seal = {
        "scope": "G03 Member B independent c1-r2",
        "method": "AI-assisted independent from provided source pixels",
        "manual_baseline": False,
        "coverage": {"pass": True, "frames_normalized": 480, "images_expected": 3, "points_normalized": 150},
        "exports": exports,
    }
    (tmp_path / "ai-overlap-seal.json").write_text(json.dumps(seal))
    require_seal(tmp_path)
    next(overlap.iterdir()).write_bytes(b"changed")
    with pytest.raises(ValueError, match="ZIP differs"):
        require_seal(tmp_path)
