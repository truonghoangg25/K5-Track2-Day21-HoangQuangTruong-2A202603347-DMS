from pathlib import Path
from zipfile import ZipFile

import pytest

from dms_lab.config import load_config
from submission.tools.event_boundaries import boundary_rows
from submission.tools.qc_support import cleaned_archive


def confirmed_rows():
    return [dict(clip_id="g03-c1", driver_id="drv-g03", task_frame=str(i), obs="observed",
                 eye="open", eye_left="open", eye_right="open", mouth="closed",
                 gaze="road", review_reason="none") for i in range(480)]


def test_boundary_handoff():
    rows = confirmed_rows()
    for i in range(25, 41):
        rows[i].update(eye="closed", eye_left="closed", eye_right="closed")
    rows[41].update(obs="outside")
    for i in range(450, 480):
        rows[i].update(mouth="yawn", gaze="phone")
    rows[0].update(eye="closed", eye_left="closed", eye_right="closed")
    rows[1].update(eye="unknown", eye_left="closed", review_reason="asymmetric")
    found = {(r["frame"], r["attribute"]): r for r in boundary_rows(rows, load_config())}
    assert found[0, "eyes_closed_event"]["review_reason"] == "partial_event"
    assert found[1, "eyes_closed_event"]["value"] == "unknown"
    assert found[25, "eyes_closed_event"]["value"] == "true"
    assert (41, "eyes_closed_event") not in found
    assert found[42, "eyes_closed_event"]["value"] == "false"
    assert found[450, "yawn_event"]["event_status"] == "confirmed"
    assert found[450, "phone_event"]["value"] == "true"


def test_asymmetric_bad_reason_refused():
    rows = confirmed_rows()
    rows[22].update(eye="unknown", eye_left="closed")
    with pytest.raises(ValueError, match="asymmetric"):
        list(boundary_rows(rows, load_config()))


def test_clean_zip_keeps_geometry_and_raw(tmp_path):
    path = tmp_path / "day21-g03-landmark-g03-c1.zip"
    blob = b'<annotations><version>1.1</version><meta><task><name>day21-g03-landmark-g03-c1</name><size>1</size><owner><email>test@example.test</email></owner><assignee><name>Example Name</name></assignee></task></meta><image id="0" name="anchor.png" width="640" height="480"><box label="face" xtl="1" ytl="2" xbr="3" ybr="4"/></image></annotations>'
    with ZipFile(path, "x") as z:
        z.writestr("annotations.xml", blob)
    source = path.read_bytes()
    result = cleaned_archive(path, ("images", 1, {"anchor.png"}))
    assert b"example.test" not in result and b"Example Name" not in result
    assert b'xtl="1" ytl="2" xbr="3" ybr="4"' in result
    assert path.read_bytes() == source
    with ZipFile(path, "a") as z:
        z.writestr("images/anchor.jpg", b"placeholder")
    with pytest.raises(ValueError, match="only annotations.xml"):
        cleaned_archive(path, ("images", 1, {"anchor.png"}))


def test_sanitize_refuses_task_mapping_change(tmp_path: Path):
    path = tmp_path / "day21-g03-landmark-g03-c1.zip"
    with ZipFile(path, "x") as z:
        z.writestr("annotations.xml", '<annotations><version>1.1</version><meta><task><name>other-task</name><size>1</size></task></meta><image id="0" name="anchor.png" width="2" height="2"/></annotations>')
    with pytest.raises(ValueError, match="wrong task"):
        cleaned_archive(path, ("images", 1, {"anchor.png"}))
