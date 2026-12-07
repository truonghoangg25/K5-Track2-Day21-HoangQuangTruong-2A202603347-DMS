from pathlib import Path
from zipfile import ZipFile

import pytest

from dms_lab.config import load_config
from dms_lab.cvat_adapter import parse_xml
from dms_lab.manifests import Manifest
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


def test_privacy_copy_preserves_outside_keyframe_and_name_mapping(tmp_path):
    name = "day21-g03-state-g03-c1"
    path = tmp_path / f"{name}.zip"
    original = f"""<annotations><version>1.1</version><meta><task>
      <id>24</id><name>{name}</name><size>2</size><mode>interpolation</mode>
      <bugtracker>http://localhost:8080/tasks/24</bugtracker>
      <segments><segment><id>31</id><start>0</start><stop>1</stop>
      <url>http://localhost:8080/api/jobs/32</url></segment></segments>
      <owner><email>test@example.test</email></owner>
      </task></meta><track id="0" label="face_state">
      <box frame="0" outside="0" keyframe="1" xtl="10" ytl="10" xbr="80" ybr="80">
       <attribute name="role">driver</attribute><attribute name="driver_id">drv-g03</attribute>
       <attribute name="eye">open</attribute></box>
      <box frame="1" outside="1" keyframe="1" xtl="10" ytl="10" xbr="80" ybr="80"/>
      </track></annotations>""".encode()
    with ZipFile(path, "x") as z:
        z.writestr("annotations.xml", original)
    before = path.read_bytes()
    local = cleaned_archive(path, ("video", 2, set()))
    clean = cleaned_archive(path, ("video", 2, set()), strip_live_ids=True)
    assert b"localhost" in local and b"<id>24</id>" in local
    assert b"localhost" not in clean and b"example.test" not in clean
    pe = parse_xml(name, clean)
    assert pe.task_id is None and pe.segments == [(None, 0, 1)]
    assert pe.tracks == parse_xml(name, original).tracks
    man = Manifest(tmp_path, {"g03-c1": {}}, [], [], [])
    assert man.clip_for_task(pe.task_id, pe.task_name) == "g03-c1"
    assert path.read_bytes() == before
