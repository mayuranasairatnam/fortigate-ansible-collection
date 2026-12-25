#!/usr/bin/python
# -*- coding: utf-8 -*-
"""
Read a current or saved FortiOS upgrade report.

input:
- host (str): FortiGate hostname or IP address.
- port (int): HTTPS port. Defaults to 443.
- access_token (str): API token. Defaults to FORTIOS_ACCESS_TOKEN without session credentials.
- username (str): Administrator name for session login.
- password (str): Administrator password for session login.
- validate_certs (bool): Verify the HTTPS certificate and hostname by default.
- ca_path (str): Optional PEM file with trusted certificates.
- timeout (int): Request timeout in seconds.
- vdom (str): Virtual domain or global scope.
- report_type (str): Select current (default) or saved.

output:
- changed (bool): Always false.
- report (raw): Contents returned by the monitor endpoint.
- firmware_version (str): Installed release when available.
- report_type (str): Selected report.
- http_status (int): HTTP response code when available.
"""

import json
from urllib.parse import urlencode

from ansible_collections.netauto.fortigate.plugins.module_utils.client import (
    FortiOS,
    make_module,
)

DOCUMENTATION = r"""
module: upgrade_report
short_description: Read the current or saved FortiOS upgrade report
version_added: "1.0.0"
author: Mayuran Asairatnam
description:
  - Fetches a report through the FortiOS monitor API without changing the device.
  - On failure, queries system status for the installed firmware version.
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
    report_type:
        description: Report to retrieve.
        type: str
        choices: [current, saved]
        default: current
"""

EXAMPLES = r"""
- name: Read saved report
  netauto.fortigate.upgrade_report:
    host: "{{ ansible_host }}"
    report_type: saved
    access_token: "{{ lookup('env', 'FORTIOS_ACCESS_TOKEN') }}"
  register: upgrade
"""

RETURN = r"""
report:
  description: FortiOS report contents.
  type: raw
  returned: success
report_type:
  description: Requested report.
  type: str
  returned: always
firmware_version:
  description: Installed FortiOS version when available.
  type: str
  returned: always
http_status:
  description: HTTP status of the report request when available.
  type: int
  returned: always
"""


def read_monitor(connection, path, vdom):
    """
    Read a monitor endpoint and preserve HTTP errors for diagnosis.

    Input:
        connection: FortiOS client for monitor requests.
        path: Monitor endpoint path for the request.
        vdom: Virtual domain to query.

    Output:
        Pair containing the HTTP status or None and a response dictionary, empty when no usable
        data is available.
    """
    query = urlencode({"vdom": vdom}) if vdom != "global" else "scope=global"
    try:
        code, body = connection.send_request(
            method="GET", url="/api/v2/monitor/system/" + path + "?" + query
        )
    except OSError:
        return None, {}
    try:
        data = json.loads(body)
    except (ValueError, TypeError):
        return code, {}
    if not isinstance(data, dict):
        return code, {}
    if data.get("status") == "error" and code == 200:
        code = data.get("http_status", code)
    return code, data


def fetch_report(connection, report_type, vdom):
    """
    Fetch the report and distinguish missing data from an unavailable endpoint.

    Input:
        connection: FortiOS client for monitor requests.
        report_type: Current or saved report selector.
        vdom: Virtual domain to query.

    Output:
        Ansible result dictionary with the report or failure diagnostics.
    """
    code, data = read_monitor(connection, "upgrade-report/" + report_type, vdom)
    result = dict(
        changed=False,
        report_type=report_type,
        http_status=code,
        firmware_version=data.get("version"),
    )
    if code == 200 and data.get("status") != "error" and data.get("results") is not None:
        return dict(result, report=data["results"])

    status, system = read_monitor(connection, "status", vdom)
    if status == 200 and system.get("version"):
        result["firmware_version"] = system["version"]
    version = result["firmware_version"] or "unknown"
    if code in (404, 405, 501):
        reason = "Upgrade report API is unsupported or the endpoint is missing"
        if code == 404:
            exists, info = read_monitor(connection, "upgrade-report/exists", vdom)
            if exists == 200 and info.get("status") == "success":
                reason = "The requested upgrade report is unavailable"
    elif code in (401, 403):
        reason = "Access denied. Check the API token and permissions"
    elif code is None:
        reason = "No response from the API. Could not verify endpoint support"
    else:
        reason = "Invalid or incomplete API response"
    return dict(
        result,
        failed=True,
        msg=f"{reason} (FortiOS {version}, report {report_type}, HTTP {code or 'unknown'}).",
    )


def main():
    """
    Return the selected report or fail with firmware and HTTP details.

    Input:
        None.

    Output:
        None. Pass the report or failure details to Ansible and close the session.
    """
    module = make_module(report_type=dict(type="str", choices=["current", "saved"], default="current"))
    connection = FortiOS(module)
    connection.login()
    try:
        result = fetch_report(connection, module.params["report_type"], module.params["vdom"])
    finally:
        connection.logout()
    if result.pop("failed", False):
        module.fail_json(**result)
    module.exit_json(**result)


if __name__ == "__main__":
    main()
