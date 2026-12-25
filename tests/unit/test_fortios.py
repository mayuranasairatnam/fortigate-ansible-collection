"""FortiOS report retrieval, policy lookups and error handling."""

import json
from unittest import TestCase
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest

from ansible_collections.netauto.fortigate.plugins.module_utils import client
from ansible_collections.netauto.fortigate.plugins.modules import (
    policy_lookup,
    upgrade_report,
)


class Finished(Exception):
    """Stop the simulated module when it returns to Ansible."""


@pytest.fixture
def module():
    """
    Create a mock Ansible module that stops execution on success or failure.

    Input:
        None.

    Output:
        Mock module with the default VDOM and report type.
    """
    task = Mock(check_mode=False)
    task.params = dict(vdom="root", report_type="current")
    task.exit_json.side_effect = Finished
    task.fail_json.side_effect = Finished
    return task


@pytest.fixture
def api():
    """
    Create a mock FortiOS connection for report requests.

    Input:
        None.

    Output:
        Mock connection for simulating API responses.
    """
    return Mock()


@pytest.mark.parametrize("kind", ["current", "saved"])
def test_reports(api, kind):
    """
    Verify that each report type uses the correct endpoint and leaves the device unchanged.

    Input:
        api: Mock FortiOS connection for report requests.
        kind: Current or saved report type.

    Output:
        None. Raise an assertion error if the check fails.
    """
    api.send_request.return_value = (200, '{"results":{"state":"done"}}')
    result = upgrade_report.fetch_report(api, kind, "root")
    assert result["report"] == {"state": "done"}
    assert result["changed"] is False
    api.send_request.assert_called_once_with(
        method="GET", url=f"/api/v2/monitor/system/upgrade-report/{kind}?vdom=root"
    )


@pytest.mark.parametrize(
    "response,probe,message",
    [
        ((404, "Not found"), (404, ""), "unsupported"),
        ((404, "{}"), (200, '{"status":"success","results":false}'), "unavailable"),
        ((403, "{}"), None, "Access denied"),
        ((500, ""), None, "Invalid or incomplete API response"),
        ((200, "<html>"), None, "Invalid or incomplete API response"),
        (TimeoutError(), None, "No response from the API"),
    ],
)
def test_report_failures(api, response, probe, message):
    """
    Verify that failed report requests include the expected diagnosis and firmware version.

    Input:
        api: Mock FortiOS connection for report requests.
        response: Simulated report response or exception.
        probe: Simulated response to the report existence check.
        message: Expected diagnostic text.

    Output:
        None. Raise an assertion error if the check fails.
    """
    api.send_request.side_effect = [response, (200, '{"version":"v7.4.1"}'), probe]
    result = upgrade_report.fetch_report(api, "saved", "root")
    assert result["failed"]
    assert message in result["msg"]
    assert "FortiOS v7.4.1, report saved, HTTP " in result["msg"]
    assert result["firmware_version"] == "v7.4.1"
    assert api.send_request.call_args_list[1].kwargs["url"] == "/api/v2/monitor/system/status?vdom=root"


def test_unreachable(api):
    """
    Verify the diagnostic for an unreachable controller and unknown firmware version.

    Input:
        api: Mock FortiOS connection for report requests.

    Output:
        None. Raise an assertion error if the check fails.
    """
    api.send_request.side_effect = TimeoutError()
    result = upgrade_report.fetch_report(api, "current", "root")
    assert result["firmware_version"] is None
    assert result["msg"] == (
        "No response from the API. Could not verify endpoint support "
        "(FortiOS unknown, report current, HTTP unknown)."
    )


@pytest.fixture
def session(module, monkeypatch):
    """
    Configure a password session without opening a network connection.

    Input:
        module: Mock Ansible module holding credentials and failure details.
        monkeypatch: Pytest fixture for replacing HTTPSConnection.

    Output:
        Pair containing the configured client and its mock HTTPS connection.
    """
    module.params.update(host="localhost", port=443, timeout=5, validate_certs=True,
                         ca_path=None, username="tester", password="a&b", access_token=None)
    module.no_log_values = set()
    connection = Mock()
    monkeypatch.setattr(client, "HTTPSConnection", lambda *args, **kwargs: connection)
    return client.FortiOS(module), connection


def response(code, body, *cookies):
    """
    Simulate an HTTPS response for authentication tests.

    Input:
        code: HTTP status code.
        body: Response body in bytes.
        cookies: Set-Cookie header values.

    Output:
        Mock HTTP response exposing the supplied status, headers and body.
    """
    result = Mock(status=code)
    result.headers.get_all.return_value = cookies
    result.read.return_value = body
    return result


def test_session_key(session):
    """
    Verify that login supplies a bearer key and logout clears it.

    Input:
        session: FortiOS client and mock HTTPS connection.

    Output:
        None. Raise an assertion error if the check fails.
    """
    api, conn = session
    conn.getresponse.side_effect = [
        response(200, b'{"status_code":"LOGIN_SUCCESS","session_key":"private-key"}'),
        response(200, b'{}'), response(200, b'{}'),
    ]
    api.login()
    api.send_request("GET", "/report")
    api.logout()
    assert conn.request.call_args_list[1].kwargs["headers"]["Authorization"] == "Bearer private-key"
    assert conn.request.call_args.args == ("DELETE", "/api/v2/authentication")
    assert api.bearer is None


def test_cookie_login(session):
    """
    Verify that cookie fallback encodes credentials and sends the session and CSRF headers.

    Input:
        session: FortiOS client and mock HTTPS connection.

    Output:
        None. Raise an assertion error if the check fails.
    """
    api, conn = session
    conn.getresponse.side_effect = [
        response(404, b''),
        response(200, b'1', 'APSCOOKIE_1=abc; Secure', 'ccsrftoken="xyz"; Secure'),
        response(200, b'{}'), response(200, b'{}'),
    ]
    api.login()
    api.send_request("PUT", "/job", {})
    api.logout()
    assert "secretkey=a%26b" in conn.request.call_args_list[1].kwargs["body"]
    headers = conn.request.call_args_list[2].kwargs["headers"]
    assert headers["X-CSRFTOKEN"] == "xyz"
    assert "APSCOOKIE_1=abc" in headers["Cookie"]
    assert conn.request.call_args.args == ("POST", "/logout")


def test_invalid_password_is_not_retried(session):
    """
    Verify that an HTTP 401 response stops authentication after one request.

    Input:
        session: FortiOS client and mock HTTPS connection.

    Output:
        None. Raise an assertion error if the check fails.
    """
    api, conn = session
    conn.getresponse.return_value = response(401, b'{}')
    with pytest.raises(Finished):
        api.login()
    conn.request.assert_called_once()


def test_logout_after_api_failure(module, api, monkeypatch):
    """
    Verify that a failed report request closes the FortiOS session.

    Input:
        module: Mock Ansible module for the report request.
        api: Mock connection that simulates a network failure.
        monkeypatch: Pytest fixture for replacing the module and connection factories.

    Output:
        None. Assert that the report fails and logs out exactly once.
    """
    monkeypatch.setattr(upgrade_report, "make_module", Mock(return_value=module))
    monkeypatch.setattr(upgrade_report, "FortiOS", Mock(return_value=api))
    api.send_request.side_effect = OSError()
    with pytest.raises(Finished):
        upgrade_report.main()
    module.fail_json.assert_called_once()
    api.logout.assert_called_once()


def test_tls_login_error_is_distinct_from_credentials(session, module):
    """
    Verify that TLS failures identify the endpoint without exposing the password.

    Input:
        session: FortiOS client and mock HTTPS connection.
        module: Mock Ansible module holding credentials and failure details.

    Output:
        None. Raise an assertion error if the check fails.
    """
    api, conn = session
    error = client.ssl.SSLError()
    error.reason = "DECRYPTION_FAILED_OR_BAD_RECORD_MAC"
    conn.request.side_effect = error
    with pytest.raises(Finished):
        api.login()
    result = module.fail_json.call_args.kwargs
    assert result["tls_error"] == error.reason
    assert "localhost:443" in result["msg"]
    assert module.params["password"] not in result["msg"]
    conn.request.assert_called_once()


def test_non_json_login_response(session, module):
    """
    Verify that invalid JSON diagnostics omit the private response body.

    Input:
        session: FortiOS client and mock HTTPS connection.
        module: Mock Ansible module holding credentials and failure details.

    Output:
        None. Raise an assertion error if the check fails.
    """
    api, conn = session
    conn.getresponse.return_value = response(200, b"<html>private data</html>")
    with pytest.raises(Finished):
        api.login()
    message = module.fail_json.call_args.kwargs["msg"]
    assert "invalid JSON" in message
    assert "private data" not in message


@pytest.mark.parametrize("status", ["LOGIN_FAILED", "LOGIN_PRE_DISCLAIMER", "LOGIN_TOKEN_REQUIRED"])
def test_login_diagnostics(session, module, status):
    """
    Verify that login failures report the status without exposing the session key.

    Input:
        session: FortiOS client and mock HTTPS connection.
        module: Mock Ansible module holding credentials and failure details.
        status: FortiOS login status message to simulate.

    Output:
        None. Raise an assertion error if the check fails.
    """
    api, conn = session
    conn.getresponse.return_value = response(
        200, ('{"status_code":3,"status_message":"%s","session_key":"sensitive"}' % status).encode()
    )
    with pytest.raises(Finished):
        api.login()
    details = module.fail_json.call_args.kwargs
    assert details["login_status"] == status
    assert details["login_code"] == 3
    assert "sensitive" not in str(details)
    assert client.json.loads(conn.request.call_args.kwargs["body"])["ack_pre_disclaimer"] is True
    conn.request.assert_called_once()


def test_disable_disclaimer(session, module):
    """
    Verify that disabling disclaimer acceptance omits both acknowledgement fields.

    Input:
        session: FortiOS client and mock HTTPS connection.
        module: Mock Ansible module holding credentials and failure details.

    Output:
        None. Raise an assertion error if the check fails.
    """
    api, conn = session
    module.params["acknowledge_disclaimer"] = False
    conn.getresponse.return_value = response(
        200, b'{"status_code":5,"status_message":"LOGIN_SUCCESS","session_key":"key"}'
    )
    api.login()
    body = client.json.loads(conn.request.call_args.kwargs["body"])
    assert "ack_pre_disclaimer" not in body and "ack_post_disclaimer" not in body
    assert api.bearer == "key"


def policy_response(results):
    """
    Encode a successful FortiOS policy or route response.

    Input:
        results: Payload for the results field.

    Output:
        Pair containing HTTP status 200 and a JSON success response.
    """
    return 200, json.dumps({"status": "success", "results": results})


class PolicyLookupTests(TestCase):
    def setUp(self):
        """
        Prepare an IPv4 DNS flow and a mock FortiOS connection.

        Input:
            None.

        Output:
            None. Store the sample flow and mock client on the test instance.
        """
        self.rule = dict(srcip="10.0.100.10", dstip="1.1.1.1", dport=53, protocol="tcp")
        self.api = Mock()

    def check_flow(self, *responses):
        """
        Run the sample policy lookup against a sequence of mock replies.

        Input:
            responses: Ordered HTTP replies for the simulated lookup.

        Output:
            Lookup result for the sample flow using the supplied replies.
        """
        self.api.send_request.side_effect = responses
        return policy_lookup.lookup(self.api, "lab & test", self.rule, policy_lookup.protocol_number(self.rule))

    def test_explicit_policy(self):
        """
        Verify that an explicit deny retains its services and uses correctly encoded lookup
        parameters.

        Input:
            None.

        Output:
            None. Raise an assertion error if the check fails.
        """
        policy = dict(policyid=7, name="DNS", action="deny", nat="disable",
                      service=[{"name": "DNS"}, {"name": "DNS-TCP"}])
        result = self.check_flow(policy_response({"interface": "port 1"}), policy_response({"policy_id": "7"}),
                                 policy_response([policy]))
        self.assertEqual(result["reason"], "matched")
        self.assertEqual(result["action"], "deny")
        self.assertEqual(result["service"], ["DNS", "DNS-TCP"])
        queries = []
        for call in self.api.send_request.call_args_list:
            method, url = call.args
            self.assertEqual(method, "GET")
            queries.append(parse_qs(urlsplit(url).query))
            self.assertEqual(queries[-1]["vdom"], ["lab & test"])
        self.assertEqual(queries[0]["destination"], [self.rule["srcip"]])
        self.assertEqual(queries[1]["protocol"], ["6"])
        self.assertEqual(queries[1]["srcintf"], ["port 1"])

    def test_blackhole(self):
        """
        Verify that a null route stops the lookup after the routing request.

        Input:
            None.

        Output:
            None. Raise an assertion error if the check fails.
        """
        self.assertEqual(self.check_flow(policy_response({"interface": "Null"}))["reason"], "blackhole_route")
        self.api.send_request.assert_called_once()

    def test_implicit_deny(self):
        """
        Verify that policy ID zero yields an implicit denial without a policy detail request.

        Input:
            None.

        Output:
            None. Raise an assertion error if the check fails.
        """
        result = self.check_flow(policy_response({"interface": "lan"}), policy_response({"policy_id": 0}))
        self.assertEqual(result["reason"], "implicit_deny")
        self.assertEqual(self.api.send_request.call_count, 2)

    def test_missing_id_is_not_deny(self):
        """
        Verify that a missing policy ID raises a validation error.

        Input:
            None.

        Output:
            None. Raise an assertion error if the check fails.
        """
        with self.assertRaisesRegex(ValueError, "policy_id"):
            self.check_flow(policy_response({"interface": "lan"}), policy_response({}))

    def test_access_denied(self):
        """
        Verify that an HTTP 403 response raises an error containing the status.

        Input:
            None.

        Output:
            None. Raise an assertion error if the check fails.
        """
        with self.assertRaisesRegex(ValueError, "HTTP 403"):
            self.check_flow((403, b""))

    def test_invalid_port(self):
        """
        Verify that destination port 65536 fails validation.

        Input:
            None.

        Output:
            None. Raise an assertion error if the check fails.
        """
        with self.assertRaises(ValueError):
            policy_lookup.protocol_number(dict(self.rule, dport=65536))

    def test_nested_route(self):
        """
        Verify that the lookup extracts the ingress interface from nested route entries.

        Input:
            None.

        Output:
            None. Raise an assertion error if the check fails.
        """
        route = {"success": True, "entries": [{"interface": "lan"}]}
        result = self.check_flow(policy_response(route), policy_response({"policy_id": 0}))
        self.assertEqual(result["ingress"], "lan")

    def test_empty_route(self):
        """
        Verify that an empty route list raises an error identifying the source address.

        Input:
            None.

        Output:
            None. Raise an assertion error if the check fails.
        """
        with self.assertRaisesRegex(ValueError, "No route to 10.0.100.10"):
            self.check_flow(policy_response({"success": False, "entries": []}))
