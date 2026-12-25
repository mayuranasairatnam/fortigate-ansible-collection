#!/usr/bin/python
# -*- coding: utf-8 -*-
"""
Look up FortiGate IPv4 policies using the route to each source address to infer ingress.

input:
- host (str): FortiGate hostname or IP address.
- port (int): HTTPS port. Defaults to 443.
- access_token (str): API token. Defaults to FORTIOS_ACCESS_TOKEN without session credentials.
- username (str): Administrator name for session login.
- password (str): Administrator password for session login.
- validate_certs (bool): Verify the HTTPS certificate and hostname by default.
- ca_path (str): Optional PEM file with trusted certificates.
- timeout (int): Request timeout in seconds.
- vdom (str): Virtual domain for route and policy lookups. Defaults to root.
- acknowledge_disclaimer (bool): Accept login notices by default during session authentication.
- rules (list): IPv4 flows with srcip, dstip, dport and protocol.

output:
- changed (bool): Always false.
- results (list): One result per flow in input order, including ingress, policy ID, action and reason.
"""

import json
from ipaddress import IPv4Address
from urllib.parse import urlencode

from ansible_collections.netauto.fortigate.plugins.module_utils.client import FortiOS, make_module

DOCUMENTATION = r"""
module: policy_lookup
short_description: Look up FortiGate IPv4 policies
version_added: "1.0.0"
author: Mayuran Asairatnam
description:
  - Infers ingress from the route to the source. Asymmetric routing may give a different ingress.
  - Reads matching policy details in input order.
options:
    host:
        description: FortiGate hostname or IP address without a URL scheme.
        type: str
        required: true
    port:
        description: HTTPS port.
        type: int
        default: 443
    validate_certs:
        description: Verify the server certificate and hostname.
        type: bool
        default: true
    ca_path:
        description: Local CA certificate bundle in PEM format.
        type: path
    timeout:
        description: HTTPS timeout in seconds.
        type: int
        default: 30
    access_token:
        description: API token. Defaults to FORTIOS_ACCESS_TOKEN when session credentials are absent.
        type: str
    acknowledge_disclaimer:
        description: Automatically accept the pre-login and post-login notices during session authentication.
        type: bool
        default: true
    username:
        description: Administrator name. Use with password instead of access_token.
        type: str
    password:
        description: Administrator password. Store it in Ansible Vault or prompt privately.
        type: str
    vdom:
        description: Virtual domain or global scope.
        type: str
        default: root
    rules:
        description: IPv4 flows to check.
        type: list
        elements: dict
        required: true
        suboptions:
            srcip: {description: Source IPv4 address., type: str, required: true}
            dstip: {description: Destination IPv4 address., type: str, required: true}
            dport: {description: Destination port., type: int, required: true}
            protocol: {description: IP protocol name or number., type: str, required: true}
"""

EXAMPLES = r"""
- name: Check DNS
  netauto.fortigate.policy_lookup:
    host: firewall.example.org
    rules:
      - {srcip: 10.0.100.10, dstip: 1.1.1.1, dport: 53, protocol: tcp}
"""

RETURN = r"""
results:
    description: Each input rule with ingress, policy_id, reason, action and matching policy details.
    returned: success
    type: list
    elements: dict
"""

PROTOCOLS = {"tcp": 6, "udp": 17, "icmp": 1, "sctp": 132}


def protocol_number(rule):
    """
    Validate the IPv4 addresses and destination port and return the IP protocol number.

    Input:
        rule: IPv4 flow with source, destination, port and protocol.

    Output:
        Integer IP protocol number from 0 to 255.
    """
    IPv4Address(rule["srcip"])
    IPv4Address(rule["dstip"])
    if not 0 <= rule["dport"] <= 65535:
        raise ValueError("dport must be between 0 and 65535")
    value = rule["protocol"].lower()
    if value in PROTOCOLS:
        return PROTOCOLS[value]
    if value.isdecimal() and 0 <= int(value) <= 255:
        return int(value)
    raise ValueError("Expected tcp, udp, icmp, sctp or an IP protocol number (0-255)")


def get(api, path, vdom, **params):
    """
    Read the results from a FortiOS API endpoint in the selected VDOM.

    Input:
        api: FortiOS client for the request.
        path: Endpoint path relative to /api/v2/.
        vdom: Virtual domain to query.
        params: Additional query parameters.

    Output:
        Decoded results field from the FortiOS response.
    """
    query = urlencode(dict(params, vdom=vdom))
    code, body = api.send_request("GET", f"/api/v2/{path}?{query}")
    if code != 200:
        raise ValueError(f"{path} failed (HTTP {code})")
    data = json.loads(body)
    if not isinstance(data, dict) or data.get("status") == "error" or "results" not in data:
        raise ValueError(f"Invalid FortiOS response for {path}")
    return data["results"]


def lookup(api, vdom, rule, protocol):
    """
    Infer the ingress interface and return the matching policy or the reason for denial.

    Input:
        api: FortiOS client for route and policy queries.
        vdom: Virtual domain to query.
        rule: IPv4 flow with source, destination, port and protocol.
        protocol: Numeric IP protocol identifier.

    Output:
        Dictionary containing the flow, ingress interface, policy ID, action and match or denial
        details.
    """
    route = get(api, "monitor/router/lookup/select/", vdom, destination=rule["srcip"])
    if isinstance(route, dict) and "entries" in route:
        entries = route["entries"]
        if not isinstance(entries, list) or not entries or route.get("success") is False:
            raise ValueError(f"No route to {rule['srcip']} in VDOM {vdom}")
        route = entries[0]
    ingress = route.get("interface") if isinstance(route, dict) else None
    if not isinstance(ingress, str) or not ingress.strip():
        raise ValueError("Route lookup returned no source interface")
    result = dict(rule=rule, ingress=ingress, policy_id=0, action="deny")
    if ingress.lower() == "null":
        return dict(result, reason="blackhole_route")

    match = get(api, "monitor/firewall/policy-lookup", vdom, ipv6="false", ipVersion="ipv4",
                sourceip=rule["srcip"], srcintf=ingress, dest=rule["dstip"],
                destport=rule["dport"], protocol=protocol)
    value = match.get("policy_id") if isinstance(match, dict) else None
    if not str(value).isdecimal():
        raise ValueError("Policy lookup returned no valid policy_id")
    policy_id = int(value)
    if policy_id == 0:
        return dict(result, reason="implicit_deny")

    rows = get(api, f"cmdb/firewall/policy/{policy_id}", vdom)
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        raise ValueError(f"Missing firewall policy {policy_id}")
    policy = rows[0]
    if str(policy.get("policyid")) != str(policy_id) or not policy.get("action"):
        raise ValueError(f"Invalid firewall policy {policy_id}")
    result.update(reason="matched", policy_id=policy_id, name=policy.get("name"),
                  action=policy["action"], nat=policy.get("nat"))
    for field in ("srcintf", "srcaddr", "dstintf", "dstaddr", "service"):
        result[field] = [entry["name"] for entry in policy.get(field, [])]
    return result


def main():
    """
    Validate all flows and look up their policies in a single FortiOS session.

    Input:
        None.

    Output:
        None. Report the lookup results or an error through Ansible and close the session after
        login.
    """
    module = make_module(rules=dict(type="list", elements="dict", required=True, options=dict(
        srcip=dict(type="str", required=True), dstip=dict(type="str", required=True),
        dport=dict(type="int", required=True), protocol=dict(type="str", required=True),
    )))
    rules = module.params["rules"]
    results = []
    api = FortiOS(module)
    try:
        protocols = [protocol_number(rule) for rule in rules]
        api.login()
        try:
            for rule, protocol in zip(rules, protocols):
                results.append(lookup(api, module.params["vdom"], rule, protocol))
        finally:
            api.logout()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        module.fail_json(msg=str(exc), results=results, changed=False)
    module.exit_json(changed=False, results=results)


if __name__ == "__main__":
    main()
