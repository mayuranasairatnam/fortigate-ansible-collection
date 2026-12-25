# Installation and configuration

[Back to README](../README.md)

## Requirements

Use Python 3.10 or later and Ansible Core on the control node.

## Install the collection

From the collection source directory, build and install the archive locally.

```sh
ansible-galaxy collection build --force
ansible-galaxy collection install ./netauto-fortigate-1.0.0.tar.gz --force
ansible-doc netauto.fortigate.policy_lookup
ansible-doc netauto.fortigate.upgrade_report
```

## Configure the playbook

Set the FortiGate hostname and VDOM. Provide an API token or use Vault for session credentials.

## Connection settings

Use a FortiOS API token or sign in with a username and password. Each password-based task opens its own session. See [connection settings](authentication.md#connection-settings).

## First run

Set up [API access](authentication.md). Save this play as `report.yml` and
replace the example hostname with the controller address.

```yaml
---
- name: Read the current upgrade report
  hosts: localhost
  connection: local
  gather_facts: false
  tasks:
    - name: Request the report
      netauto.fortigate.upgrade_report:
        host: fortigate.example.invalid
        report_type: current
      register: upgrade

    - name: Display the report
      ansible.builtin.debug:
        var: upgrade.report
```

Run `ansible-playbook -i localhost, report.yml`. The controller may have no
report available even when authentication succeeds. See [report errors](modules.md#upgrade-reports).

Choose a [playbook](../README.md#playbooks) from the collection.
Copy it outside the collection before adding private settings. The local
`inventory/` directory is excluded from Git and the archive.

## Updates and migration

After an update, run `ansible-galaxy collection list netauto.fortigate` and check which installation your playbook uses. Keep private variables outside the collection.

## TLS certificate verification

Keep certificate verification enabled. Check the hostname and trust chain on the execution host if a connection fails.
