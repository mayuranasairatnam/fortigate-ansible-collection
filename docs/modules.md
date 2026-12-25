# Module reference

[Back to README](../README.md)

## Automation scope

Use `upgrade_report` for report data and `policy_lookup` for IPv4 flows. Both modules return results without changing firewall configuration.

## Connection and parameters

Provide the FortiGate host, VDOM and [authentication settings](authentication.md). Both modules run locally and use HTTPS.

## Modules and results

### Upgrade reports

The [report playbook](../playbooks/upgrade_report.yml) accepts
`fortigate_report_types: [current, saved]` or a list containing just one type.

Use `netauto.fortigate.upgrade_report` with `report_type: current` (default)
or `report_type: saved`. Both modes read the monitor API and return `report`
with `changed: false`, including in check mode.

If the report request fails, the module queries `system/status` for the
installed firmware version. Inspect `msg`, `http_status` and `firmware_version`.
The version may be unavailable if the controller cannot be reached. For HTTP
404 the module also checks `system/upgrade-report/exists` to distinguish a
missing report from an unavailable endpoint.

### IPv4 policy lookup

Use `netauto.fortigate.policy_lookup` to check IPv4 flows in a single VDOM
(default `root`). The module runs the same read-only queries in check mode and
returns `changed: false`. The [example playbook](../playbooks/policy_lookup.yml)
supports API tokens and session login.

```yaml
- name: Check DNS traffic
  netauto.fortigate.policy_lookup:
    host: "{{ fortigate_host }}"
    rules:
      - {srcip: 10.0.100.10, dstip: 1.1.1.1, dport: 53, protocol: tcp}
      - {srcip: 10.0.100.11, dstip: 1.1.1.1, dport: 53, protocol: udp}
  register: lookup_result
```

Each rule requires source and destination IPv4 addresses (`srcip` and `dstip`),
a destination port (`dport`, 0–65535) and a `protocol` (`tcp`, `udp`, `icmp`,
`sctp` or an IP protocol number from 0 to 255).

The module uses the first route to the source to infer the incoming interface.
With asymmetric routing, this may differ from the actual incoming interface.
A missing route or an invalid API response fails the task.

`lookup_result.results` preserves input order. Each entry includes the original
`rule`, inferred `ingress`, `policy_id`, `action` and `reason`.

| Reason | Meaning |
| --- | --- |
| `matched` | An explicit policy matched. Check `action` to see whether it accepts or denies the flow. |
| `implicit_deny` | FortiGate returned policy ID 0. |
| `blackhole_route` | The route to the source points to `Null`. The module skips the policy query and reports ID 0 and action `deny`. |

For explicit matches, the result also includes `name`, `srcintf`, `srcaddr`,
`dstintf`, `dstaddr`, `service` and `nat`. The policy ID identifies the configured
rule and can differ from its position in the policy list.

## Check mode and limitations

Both modules perform read-only API calls in check mode. Access to the selected VDOM is still required.
