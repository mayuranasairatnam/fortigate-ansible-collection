#!/usr/bin/env python3
"""
Prepare an automatic patch release from the validated main commit.
"""

import argparse
import os
from pathlib import Path
import re
import subprocess

import yaml

VERSION_PATTERN = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")


def git(*args):
    """
    Run Git without interpreting arguments as shell code.

    Input:
        args: Command arguments in execution order.

    Output:
        Standard output with surrounding whitespace removed.
    """
    return subprocess.check_output(["git", *args], text=True).strip()


def parse_version(value):
    """
    Accept stable major.minor.patch collection versions.

    Input:
        value: Collection version to validate.

    Output:
        Tuple of integer major, minor and patch components.
    """
    if not isinstance(value, str) or not VERSION_PATTERN.fullmatch(value):
        raise ValueError(f"Expected a stable major.minor.patch version, got {value!r}")
    return tuple(int(part) for part in value.split("."))


def next_version(current, tags):
    """
    Use the configured baseline or increment the highest existing release tag.

    Input:
        current: Configured baseline version.
        tags: Existing Git tag names.

    Output:
        Selected release version as a dotted string.
    """
    baseline = parse_version(current)
    versions = [
        parse_version(tag[1:])
        for tag in tags
        if tag.startswith("v") and VERSION_PATTERN.fullmatch(tag[1:])
    ]
    if not versions:
        return current
    major, minor, patch = max(versions)
    return ".".join(map(str, max(baseline, (major, minor, patch + 1))))


def prepare(source_sha):
    """
    Prepare a tag locally, or recover the same release when a job is retried.

    Input:
        source_sha: Commit validated by the workflow.

    Output:
        Workflow output mapping with a release flag and, when eligible, tag, version and
        artifact path. May update the checkout, commit metadata and create a local tag.
    """
    if Path(git("rev-parse", "--show-toplevel")).resolve() != Path.cwd().resolve() or not Path("galaxy.yml").is_file():
        raise ValueError("Run release preparation from a standalone collection repository.")
    git("fetch", "origin", "main", "--tags")
    source_sha = git("rev-parse", "--verify", source_sha + "^{commit}")
    remote_sha = git("rev-parse", "origin/main")
    if remote_sha != source_sha:
        # A prior attempt may already have pushed its version-only commit.
        parents = git("rev-list", "--parents", "-n", "1", remote_sha).split()[1:]
        subject = git("show", "-s", "--format=%s", remote_sha)
        changed = git("diff-tree", "--no-commit-id", "--name-only", "-r", remote_sha)
        version = yaml.safe_load(git("show", remote_sha + ":galaxy.yml"))["version"]
        parse_version(version)
        tag = "v" + version
        if (
            parents != [source_sha]
            or subject != "chore: release " + tag
            or changed != "galaxy.yml"
            or tag not in git("tag", "--points-at", remote_sha).splitlines()
        ):
            print(
                "Skipping this release: main has advanced beyond the validated commit."
            )
            return {"release": "false"}
        git("checkout", "--detach", remote_sha)
    else:
        git("checkout", "--detach", source_sha)

    metadata_path = Path("galaxy.yml")
    original = metadata_path.read_text()
    metadata = yaml.safe_load(original)
    current = metadata["version"]
    parse_version(current)
    tag = "v" + current
    # Reuse a tag already pushed for this exact commit instead of bumping again.
    if tag not in git("tag", "--points-at", "HEAD").splitlines():
        version = next_version(current, git("tag", "--list", "v*").splitlines())
        updated, count = re.subn(r"(?m)^version:.*$", "version: " + version, original)
        if count != 1:
            raise ValueError("galaxy.yml must have exactly one top-level version field")
        metadata_path.write_text(updated)
        if updated != original:
            git("add", "galaxy.yml")
            git("commit", "-m", "chore: release v" + version)
        tag = "v" + version
        git("tag", "-a", tag, "-m", "Release " + tag)
        metadata["version"] = version

    artifact = (
        f"dist/{metadata['namespace']}-{metadata['name']}-{metadata['version']}.tar.gz"
    )
    return {
        "release": "true",
        "tag": tag,
        "version": metadata["version"],
        "artifact": artifact,
    }


def main():
    """
    Write release metadata to GitHub Actions step outputs.

    Input:
        None.

    Output:
        None. Append release outputs to GITHUB_OUTPUT and print them.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-sha", required=True)
    args = parser.parse_args()
    outputs = prepare(args.source_sha)
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        for key, value in outputs.items():
            output.write(f"{key}={value}\n")
    print(outputs)


if __name__ == "__main__":
    main()
