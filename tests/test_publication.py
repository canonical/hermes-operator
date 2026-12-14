"""Publication pairs architectures and refuses stale or unapproved runs."""

import copy
import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("publication", Path(__file__).parents[1] / "scripts/publish.py")
publication = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publication)


def test_only_current_main_or_approved_local_pr_can_publish():
    assert publication.permitted("push", {"ref": "refs/heads/main"}, {"sha": "abc"}, "abc", "owner/repo")
    assert not publication.permitted("push", {"ref": "refs/heads/main"}, {"sha": "new"}, "abc", "owner/repo")
    pr = {"state": "open", "head": {"sha": "abc", "repo": {"full_name": "owner/repo"}},
          "labels": [{"name": "publish-edge"}]}
    event = {"pull_request": copy.deepcopy(pr)}
    assert publication.permitted("pull_request", event, pr, "merge", "owner/repo")
    for change in ({"labels": []}, {"state": "closed"},
                   {"head": {"sha": "new", "repo": {"full_name": "owner/repo"}}},
                   {"head": {"sha": "abc", "repo": {"full_name": "fork/repo"}}}):
        assert not publication.permitted("pull_request", event, pr | change, "merge", "owner/repo")


@pytest.mark.parametrize("failure", [None, "architecture", "upload", "superseded"])
def test_release_uses_matching_resources_after_all_uploads(tmp_path, monkeypatch, failure):
    calls = []
    revisions = iter((11, 21, 12, 22))
    for arch in ("amd64", "arm64"):
        directory = tmp_path / f"hermes-k8s-charm-{arch}"
        directory.mkdir()
        (directory / f"hermes-k8s_{arch}.charm").touch()
    def run(*args):
        calls.append(args)
        if args[:3] == ("docker", "image", "inspect"):
            arch = args[-1].split(":")[-1]
            return json.dumps([{"Architecture": "wrong" if failure == "architecture" else arch,
                                "Os": "linux", "Id": "sha256:" + arch}])
        if args[:2] in (("charmcraft", "upload"), ("charmcraft", "upload-resource")):
            if failure == "upload" and args[-2] == "arm64":
                raise RuntimeError("Upload failed")
            return json.dumps({"revision": next(revisions)})
        return ""
    monkeypatch.setattr(publication, "run", run)
    approvals = iter((True, failure != "superseded"))
    if failure:
        with pytest.raises((ValueError, RuntimeError)):
            publication.publish(tmp_path, lambda: next(approvals))
        assert not any(call[:2] == ("charmcraft", "release") for call in calls)
    else:
        assert publication.publish(tmp_path, lambda: next(approvals)) == [("amd64", 11, 21), ("arm64", 12, 22)]
        releases = [call for call in calls if call[:2] == ("charmcraft", "release")]
        assert [call[-1] for call in releases] == ["hermes-image:21", "hermes-image:22"]
        assert [call[4] for call in releases] == ["11", "12"]
