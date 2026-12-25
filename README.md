# FortiGate Ansible Collection

[<img src="docs/assets/octicons/download-16.svg" width="16" height="16" alt=""> Download Collection](https://github.com/mayuranasairatnam/fortigate-ansible-collection/releases/latest) · [<img src="docs/assets/octicons/book-16.svg" width="16" height="16" alt=""> Installation](#installation)

[<img src="docs/assets/octicons/bug-16.svg" width="16" height="16" alt=""> Report a Bug](https://github.com/mayuranasairatnam/fortigate-ansible-collection/issues/new?title=Bug%3A%20) · [<img src="docs/assets/octicons/light-bulb-16.svg" width="16" height="16" alt=""> Request a Feature](https://github.com/mayuranasairatnam/fortigate-ansible-collection/issues/new?title=Feature%3A%20) · [<img src="docs/assets/octicons/git-pull-request-16.svg" width="16" height="16" alt=""> Contribute](CONTRIBUTING.md)

---

Author: **Mayuran Asairatnam** · Collection: **netauto.fortigate**

Look up IPv4 firewall policies and retrieve FortiOS upgrade reports with Ansible.

## Automation scope

All module names use the `netauto.fortigate` prefix.

| Module | Purpose | Check mode |
| --- | --- | --- |
| `policy_lookup` | Identify the matching IPv4 firewall policy and its action for each flow | Yes |
| `upgrade_report` | Read the current or saved upgrade report and diagnose unavailable reports | Yes |

The [policy lookup example](playbooks/policy_lookup.yml) checks a list of
IPv4 flows without changing the firewall configuration. It infers the incoming
interface from the route back to the source. With asymmetric routing, the
actual incoming interface may differ.

## Authentication methods

Use a FortiOS API token or sign in with a username and password. Each password-based task opens its own session. See [Authentication and API access](docs/authentication.md).

## Installation

1. Download the [collection archive](https://github.com/mayuranasairatnam/fortigate-ansible-collection/releases/latest) or build it with `ansible-galaxy collection build`.
2. Install it with `ansible-galaxy collection install ./netauto-fortigate-1.0.0.tar.gz`.
3. Set `connection: local` and pass the FortiGate hostname or IP address as `host`.
4. Set `FORTIOS_ACCESS_TOKEN` or provide `username` and `password` for session login.
5. Run the [read-only report example](docs/installation.md#first-run) to check API access.

The collection uses the Python standard library and requires no other collections.
TLS verification is enabled by default. See [authentication](docs/authentication.md)
for session login, token handling and certificate settings.

## Playbooks

| Playbook | Purpose |
| --- | --- |
| [policy_lookup.yml](playbooks/policy_lookup.yml) | Look up IPv4 firewall policies. |
| [upgrade_report.yml](playbooks/upgrade_report.yml) | Read current and saved upgrade reports. |

## Compatibility and validation

Both modules perform read-only queries. Report availability depends on the FortiOS endpoint and stored report data. See [Development, tests and releases](docs/development.md).

## Tested environments

| Component | Tested versions |
| --- | --- |
| FortiOS API | 7.6.8, 7.6.9 |

## Documentation

| Guide | Contents |
| --- | --- |
| [Installation](docs/installation.md) | Requirements, installation and first run |
| [Authentication and API access](docs/authentication.md) | Session login, API tokens, VDOM scope and TLS verification |
| [Module reference](docs/modules.md) | Policy lookups, upgrade reports, check mode and return values |
| [IPv4 policy lookup](docs/modules.md#ipv4-policy-lookup) | Flow parameters, policy details and deny reasons |
| [Upgrade reports](docs/modules.md#upgrade-reports) | Current and saved reports, firmware lookup and errors |
| [Development](docs/development.md) | Local validation and packaging |
| [Releases](docs/releases.md) | Collection versions and package builds |

## Contributing and license

This project is independently developed and maintained. It is not affiliated with, sponsored by, or endorsed by the vendors of the products it integrates with.

See the [Contributing Guidelines](CONTRIBUTING.md) and [Code of Conduct](CODE_OF_CONDUCT.md).

Licensed under [GPL-3.0-or-later](LICENSE). Copyright (C) 2026 Mayuran Asairatnam. The collection archive includes the license text. Device and service subscriptions are separate. This software is provided without warranty.

[GitHub Octicons](https://github.com/primer/octicons) are licensed under [MIT](docs/assets/octicons/LICENSE).
