"""Publish the current validated commit to Charmhub latest/edge."""

import json
import os
from pathlib import Path
import subprocess
import sys


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def permitted(event_name, event, current, sha, repository):
    if event_name == "push":
        return event.get("ref") == "refs/heads/main" and current.get("sha") == sha
    if event_name != "pull_request":
        return False
    original = event["pull_request"]
    return (
        current.get("state") == "open"
        and original["head"]["sha"] == current["head"]["sha"]
        and current["head"]["repo"]["full_name"] == repository
        and all(any(label["name"] == "publish-edge" for label in pr["labels"])
                for pr in (original, current))
    )


def current_run():
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    name = os.environ["GITHUB_EVENT_NAME"]
    repository = os.environ["GITHUB_REPOSITORY"]
    endpoint = (f"pulls/{event['pull_request']['number']}" if name == "pull_request"
                else "commits/main")
    current = json.loads(run("gh", "api", f"repos/{repository}/{endpoint}"))
    return permitted(name, event, current, os.environ["GITHUB_SHA"], repository)


def revision(*args):
    value = json.loads(run("charmcraft", *args, "--format=json"))["revision"]
    if type(value) is not int or value < 1:
        raise ValueError("Invalid uploaded revision")
    return value


def publish(artifacts, is_current=current_run):
    if not is_current():
        print("Skipping a superseded commit or a PR without publication approval.")
        return []
    images = {}
    charms = {}
    # Validate both artifact pairs before uploading either architecture.
    for arch in ("amd64", "arm64"):
        charm = artifacts / f"hermes-k8s-charm-{arch}" / f"hermes-k8s_{arch}.charm"
        if not charm.is_file():
            raise ValueError(f"Missing {arch} charm")
        charms[arch] = charm
        run("docker", "load", "--input", str(artifacts / f"hermes-placeholder-{arch}" / "placeholder.tar"))
        image = json.loads(run("docker", "image", "inspect", f"hermes-placeholder:{arch}"))[0]
        if image["Architecture"] != arch or image["Os"] != "linux":
            raise ValueError(f"Wrong placeholder architecture for {arch}")
        images[arch] = image["Id"].removeprefix("sha256:")
    releases = []
    for arch in images:
        charm = revision("upload", str(charms[arch]))
        resource = revision("upload-resource", "hermes-k8s", "hermes-image", "--image", images[arch])
        releases.append((arch, charm, resource))
    # Upload failure leaves the existing channel unchanged.
    if not is_current():
        raise RuntimeError("Commit or PR approval changed during uploads")
    for arch, charm, resource in releases:
        run("charmcraft", "release", "hermes-k8s", "--revision", str(charm),
            "--channel", "latest/edge", "--resource", f"hermes-image:{resource}")
        print(f"Released {arch}: charm {charm}, resource {resource} to latest/edge")
    print(run("charmcraft", "status", "hermes-k8s"))
    return releases


if __name__ == "__main__":
    publish(Path(sys.argv[1]))
