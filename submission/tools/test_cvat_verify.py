"""Offline contract tests using the installed CVAT serializer's response shape."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from dms_lab.config import load_config
from dms_lab.cvat_labels import skeleton_labels, state_labels
from submission.tools import cvat_verify


@pytest.mark.parametrize("url", ["https://example.test", "http://localhost@example.test", "http://localhost:8080/path"])
def test_reject_nonlocal_origin(url):
    with pytest.raises(ValueError, match="loopback origin"):
        cvat_verify.local_host(url)


def test_skeleton_svg_live_ids_and_schema_mismatches():
    expected = skeleton_labels(load_config())
    live = deepcopy(expected)
    for label in live:
        for value, child in enumerate(label.get("sublabels", []), 101):
            child["id"] = value
            label["svg"] = label["svg"].replace(f'data-label-name="{child["name"]}"', f'data-label-id="{value}"')
    assert cvat_verify.label_schema(live) == cvat_verify.label_schema(expected)
    reversed_chain = deepcopy(live)
    for before, after in ((101, 105), (102, 104), (104, 102), (105, 101)):
        old = f'data-label-id="{before}"'
        reversed_chain[1]["svg"] = reversed_chain[1]["svg"].replace(old, f'data-label-id="tmp{after}"')
    reversed_chain[1]["svg"] = reversed_chain[1]["svg"].replace('data-label-id="tmp', 'data-label-id="')
    assert cvat_verify.label_schema(reversed_chain) != cvat_verify.label_schema(expected)
    live[1]["svg"] = live[1]["svg"].replace('data-node-to="2"', 'data-node-to="3"')
    assert cvat_verify.label_schema(live) != cvat_verify.label_schema(expected)
    a = state_labels(load_config())
    b = deepcopy(a)
    b[0]["attributes"][1]["mutable"] = True
    assert cvat_verify.label_schema(a) != cvat_verify.label_schema(b)


def test_job_coverage_excludes_other_job_types():
    jobs = [dict(id=3, type="ground_truth", start_frame=0, stop_frame=19),
            dict(id=4, type="annotation", start_frame=0, stop_frame=9),
            dict(id=5, type="annotation", start_frame=10, stop_frame=19)]
    assert [j["id"] for j in cvat_verify.job_mapping(jobs, 20, "sample")] == [4, 5]
    jobs[2]["start_frame"] = 11
    with pytest.raises(ValueError, match="job coverage"):
        cvat_verify.job_mapping(jobs, 20, "sample")


class Server:
    host = "http://localhost:8080"

    def __init__(self, cfg, media_size=480):
        self.schema = state_labels(cfg)
        self.media_size = media_size

    def me(self):
        return {"id": 1}

    def about(self):
        return {"version": "2.74.1"}

    def find_projects(self, name):
        return [{"id": 7}] if name == "day21-g03-state" else []

    def project_labels(self, project_id):
        return self.schema

    def find_tasks(self, name):
        if name == "day21-g03-state-g03-c1":
            return [{"id": 24, "project_id": 7, "size": self.media_size}]
        return []

    def task_labels(self, task_id):
        return self.schema

    def task_meta(self, task_id):
        return {"size": self.media_size, "start_frame": 0, "stop_frame": 479, "deleted_frames": [],
                "frame_filter": "", "frames": [{"width": 640, "height": 480, "name": "g03-c1.mp4"}]}

    def jobs(self, task_id):
        return [{"id": 32, "type": "annotation", "start_frame": 0, "stop_frame": 479}]


def development_inputs(monkeypatch):
    class Manifest:
        clips = {"g03-c1": {"frame_count": "480", "width": "640", "height": "480"}}

    def plan(cfg, manifest, media, clip, replica):
        suffix = "-r2" if replica == 2 else ""
        return {"prefix": "day21-g03", "missing_files": [], "tasks": [
            {"name": f"day21-g03-{kind}-g03-{clip}{suffix}", "type": kind, "clip_id": f"g03-{clip}",
             "project": f"day21-g03-{kind}", "replica": replica, "files": []}
            for kind in ("state", "landmark")]}

    monkeypatch.setattr(cvat_verify, "load_manifest", lambda _: Manifest())
    monkeypatch.setattr(cvat_verify, "plan_member_tasks", plan)
    monkeypatch.setattr(cvat_verify, "verify_task_media", lambda *args: None)
    return (Path("manifest"), Path("prepared"))


def test_verified_partial_inventory_and_complete_gate(monkeypatch):
    cfg = load_config()
    inputs = development_inputs(monkeypatch)
    server = Server(cfg)
    result = cvat_verify.verify(server, cfg, *inputs)
    assert len(result["missing"]) == 7
    assert result["tasks"][0]["jobs"] == [{"id": 32, "start": 0, "stop": 479, "type": "annotation"}]
    with pytest.raises(ValueError, match="7 expected G03 tasks missing"):
        cvat_verify.verify(server, cfg, *inputs, complete=True)


def test_existing_empty_task_can_resume_after_dry_run(monkeypatch):
    cfg = load_config()
    inputs = development_inputs(monkeypatch)
    result = cvat_verify.verify(Server(cfg, media_size=0), cfg, *inputs)
    assert result["empty"] == ["day21-g03-state-g03-c1"]
    assert result["tasks"] == []


def test_incorrect_video_size_is_rejected(monkeypatch):
    cfg = load_config()
    inputs = development_inputs(monkeypatch)
    with pytest.raises(ValueError, match="source-frame range"):
        cvat_verify.verify(Server(cfg, media_size=479), cfg, *inputs)


def test_complete_verification_checks_local_frame_and_assignment_ids(tmp_path, monkeypatch):
    task = dict(name="day21-g03-state-g03-c1", clip_id="g03-c1", type="state", replica=1,
                task_id=24, project_id=7, size=2, jobs=[{"id": 32, "start": 0, "stop": 1, "type": "annotation"}],
                frame_names=[])
    report = dict(prefix="day21-g03", host=Server.host, tasks=[task])
    record = tmp_path / "tasks.json"
    record.write_text(json.dumps(report))

    class Manifest:
        errors = []
        assignments = [dict(group_id="g03", clip_id="g03-c1", task_type="state",
                            replica="1", task_id="24", job_id="32")]

        def anchor_by_image(self):
            return {}

        def video_rows(self, clip):
            return [dict(task_id="24", task_frame=str(i), source_frame=str(i)) for i in range(2)]

    manifest = Manifest()
    monkeypatch.setattr(cvat_verify, "load_manifest", lambda *args, **kwargs: manifest)
    cvat_verify.verify_local_record(record, report)
    manifest.assignments[0]["job_id"] = "33"
    with pytest.raises(ValueError, match="assignments.csv job mapping"):
        cvat_verify.verify_local_record(record, report)
