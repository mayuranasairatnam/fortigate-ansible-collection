# Collection releases

[Back to README](../README.md)

## Validation and publication

The `Validate and release collection` workflow validates pushes and pull requests using Ansible Core on Python 3.12, 3.13 and 3.14. After all validation jobs succeed, a push to `main` publishes the collection archive to GitHub Releases. Pull requests and pushes to other branches do not publish. Tags created outside this workflow do not start a release job. You can also select **Run workflow** on `main` to retry publishing after resolving a failure.

## Versions and assets

The first release uses `galaxy.yml`'s version, initially `1.0.0`. Later changes on `main` automatically receive the next patch version: `1.0.1`, `1.0.2`, and so on. To make a minor or major release, update `galaxy.yml` to a higher stable version in your change before merging, for example `1.1.0` or `2.0.0`.

The workflow fetches existing stable `vMAJOR.MINOR.PATCH` tags and selects the higher of the configured version and the next available patch version. Prerelease versions are not supported by this release policy. Every successful push to `main` can publish a release, including documentation-only changes.

When the version changes, the workflow commits only `galaxy.yml` using `github-actions[bot]`. It builds and validates the updated collection, then atomically pushes the version commit and an annotated tag such as `v1.0.1`. The tag points to source containing the matching collection version. Pull these automated version commits before pushing your next local change.

The workflow preserves `netauto-fortigate-VERSION.tar.gz` as a workflow artifact, then uploads the same archive to a draft GitHub Release with generated notes. It publishes the draft only after upload succeeds. Install the release's collection `.tar.gz` asset with `ansible-galaxy collection install`; GitHub's automatically generated source archives are not Ansible collection artifacts. [GitHub CLI release documentation](https://cli.github.com/manual/gh_release_create)

## Repository setup

The workflow uses the built-in `GITHUB_TOKEN` with `contents: write` only in the release job. No personal access token or Galaxy token is required. Repository or organization policy must allow that permission, bot pushes to `main`, and creation of version tags. If branch or tag rules prohibit those operations, release publication fails; the workflow does not bypass protection rules. Configure the repository rules to permit the intended automation before expecting releases to succeed.

Bot pushes made with the built-in token do not trigger another push workflow, which prevents an automatic release loop. Do not replace it with a personal access token without revisiting this behavior. [GitHub token-trigger behavior](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow#triggering-a-workflow-from-a-workflow)

No Ansible Galaxy publication is configured.

## Concurrency and retries

Release jobs are serialized. If `main` has advanced beyond the validated commit, the old job skips publishing instead of including unvalidated changes. A later job validates and releases the latest changes. Git's atomic push refuses concurrent branch updates instead of overwriting them; if another push wins during packaging, the failed job can be superseded by the newer run.

If publication fails after the tag/version commit was pushed, rerun the failed workflow. It recognizes the version-only commit associated with the original validated source and reuses its tag. A manually dispatched run on the current tagged `main` commit also reuses that version. An unfinished draft is reused and its archive upload retried. An already published release is left unchanged. If additional commits have arrived, the next successful run prepares a release for the newer source.

The version preparation logic is tested using temporary local Git remotes. Actual GitHub permissions and publishing are exercised only when the workflow runs in GitHub; local validation does not push or publish anything.
