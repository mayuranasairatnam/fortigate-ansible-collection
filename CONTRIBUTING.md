# Contributing

Thank you for helping improve the FortiGate Ansible Collection. Bug reports,
documentation corrections and focused pull requests are welcome. Follow the
[Code of Conduct](CODE_OF_CONDUCT.md) in all project discussions.

## Reporting bugs

Check existing issues before opening a new one. For a bug report, include the following.

- The collection, FortiGate, Python and Ansible Core versions you use.
- The relevant playbook and variables, without credentials
  or other sensitive information.
- Steps to reproduce the problem, expected behavior and actual behavior.
- Relevant error messages and a minimal, sanitized response example if needed.

## Suggesting changes

Open an issue before making substantial changes. Describe the use case, expected behavior and impact on existing playbooks.

## Development and testing

Install Ansible Core, pytest and PyYAML in your development environment.
Run these commands from the collection directory.

```sh
python3 -m pytest tests/unit
python3 tools/check_collection.py
```

Keep shared HTTPS and argument handling in `plugins/module_utils/client.py`.
Test changes against simulated responses. Release tests use temporary local
Git repositories. Keep device inventories and operational playbooks private.

## Documentation

Keep the [module reference](docs/modules.md), examples and return descriptions consistent with the implementation. Update the [README](README.md) when the setup or scope changes.

## Security and sensitive data

Remove passwords, API tokens, session cookies, serial numbers, internal host
addresses and customer information before sharing logs or API responses.

## Pull requests

Open a pull request against `main`. Describe the change, its compatibility impact and the checks you ran.

## License and Code of Conduct

Follow the [Code of Conduct](CODE_OF_CONDUCT.md) and preserve the [collection license](LICENSE).
