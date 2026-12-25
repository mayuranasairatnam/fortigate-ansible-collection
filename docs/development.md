# Development, tests and releases

[Back to README](../README.md)

## Source layout, tests and reproducible package build

### Development setup

Install Ansible Core, pytest and PyYAML in your development environment.
Run these commands from the collection directory.

```sh
python3 -m pytest tests/unit
python3 tools/check_collection.py
```

Keep shared HTTPS and argument handling in `plugins/module_utils/client.py`.
Test changes against simulated responses. Release tests use temporary local
Git repositories. Keep device inventories and operational playbooks private.

### Source layout

Modules live in `plugins/modules/`. The shared FortiOS client lives in `plugins/module_utils/client.py`. The examples in `playbooks/` cover policy lookups and upgrade reports.

## CI and releases

Run `ansible-galaxy collection build --output-path dist` from the collection directory to create the archive. See [Releases](releases.md) for publication behavior.

## Lint checks

The validation workflow runs Ruff on Python sources, yamllint on YAML files and Ansible Lint on the example playbooks. See `.github/workflows/ci.yml` at the repository root for the commands.
