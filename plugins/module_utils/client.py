# -*- coding: utf-8 -*-
"""
Connect to FortiOS over HTTPS.
"""

import json
import os
import re
import ssl
from http.cookies import SimpleCookie, CookieError
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlencode

from ansible.module_utils.basic import AnsibleModule


def make_module(**options):
    """
    Combine connection settings and operation-specific arguments.

    Input:
        options: Additional keyword arguments for AnsibleModule.

    Output:
        Ansible module with validated connection parameters and authentication settings.
    """
    module = AnsibleModule(
        argument_spec=dict(
            host=dict(type="str", required=True),
            port=dict(type="int", default=443),
            validate_certs=dict(type="bool", default=True),
            ca_path=dict(type="path"),
            timeout=dict(type="int", default=30),
            access_token=dict(type="str", no_log=True),
            username=dict(type="str"),
            acknowledge_disclaimer=dict(type="bool", default=True),
            password=dict(type="str", no_log=True),
            vdom=dict(type="str", default="root"),
            **options,
        ),
        supports_check_mode=True,
        mutually_exclusive=[["access_token", "username"], ["access_token", "password"]],
        required_together=[["username", "password"]],
    )
    params = module.params
    if params["username"] is not None:
        if not params["username"].strip() or not params["password"]:
            module.fail_json(msg="Username and password must be nonempty.")
    elif params["access_token"] is None:
        params["access_token"] = os.environ.get("FORTIOS_ACCESS_TOKEN")
        if params["access_token"]:
            module.no_log_values.add(params["access_token"])
    if not params["username"] and not params["access_token"]:
        module.fail_json(msg="Provide access_token or both username and password.")
    return module


class FortiOS:
    """
    Send authenticated requests to one FortiGate over HTTPS.
    """

    def __init__(self, module):
        """
        Validate the destination and configure certificate verification.

        Input:
            module: Ansible module with connection settings and credentials.

        Output:
            None. Initialize the client session state and TLS context.
        """
        self.module = module
        p = module.params
        self.bearer = p["access_token"]
        self.cookies = {}
        self.csrf = None
        self.logout_request = None
        if not p["host"] or any(c in p["host"] for c in "/?#@"):
            module.fail_json(msg="Provide a hostname or IP without URL scheme.")
        if not 0 < p["port"] <= 65535 or p["timeout"] <= 0:
            module.fail_json(msg="Invalid HTTPS port or timeout.")
        try:
            self.context = ssl.create_default_context(cafile=p["ca_path"])
        except OSError:
            module.fail_json(msg="Cannot load CA certificate bundle.")
        if not p["validate_certs"]:
            self.context.check_hostname = False
            self.context.verify_mode = ssl.CERT_NONE

    def login(self, reconnect=False):
        """
        Exchange credentials for a session, falling back only on missing endpoints.

        Input:
            reconnect: Whether to propagate transient connection errors for a retry.

        Output:
            None. Keep an existing bearer token or store the new session credentials.
        """
        if self.bearer:
            return
        p = self.module.params
        credentials = dict(username=p["username"], secretkey=p["password"])
        path = "/api/v2/authentication"
        try:
            login_data = dict(credentials, password=p["password"], request_key=True)
            if p.get("acknowledge_disclaimer", True):
                login_data.update(ack_pre_disclaimer=True, ack_post_disclaimer=True)
            code, raw = self.send_request("POST", path, login_data)
            data = {}
            legacy = code in (404, 405)
            if legacy:
                self.cookies.clear()
                self.csrf = None
                path = "/logincheck"
                code, raw = self.send_request("POST", path, dict(credentials, ajax=1))
                success = raw.strip().startswith(b"1")
            else:
                data = json.loads(raw) if code == 200 else {}
                if not isinstance(data, dict):
                    data = {}
                success = data.get("status_message", data.get("status_code")) == "LOGIN_SUCCESS"
                if success:
                    self.bearer = data.get("session_key")
                    if self.bearer:
                        self.module.no_log_values.add(self.bearer)
        except ValueError:
            self.module.fail_json(msg=f"FortiOS login returned invalid JSON from {path} (HTTP {code}).")
        except OSError as exc:
            if reconnect:
                raise
            reason = exc.strerror or type(exc).__name__
            self.module.fail_json(msg=f"FortiOS connection to {p['host']}:{p['port']} failed ({reason}).")
        if reconnect and code in (502, 503, 504):
            raise OSError("Controller restarting")
        session_cookie = any(key.lower().startswith(("apscookie", "session_key")) for key in self.cookies)
        if code != 200 or not success or not (self.bearer or session_cookie):
            # Never echo the authentication response, cookies or a challenge.
            status = data.get("status_message") or data.get("status_code")
            if not isinstance(status, str) or not re.fullmatch(r"LOGIN_[A-Z0-9_]{1,64}", status):
                status = "UNKNOWN"
            details = dict(http_status=code, endpoint=path, login_status=status)
            if type(data.get("status_code")) is int:
                details["login_code"] = data["status_code"]
            if success:
                reason = "Login succeeded but no session key or recognized session cookie was returned."
            elif "DISCLAIMER" in status:
                reason = "The controller requires a login notice. Review the notices and session settings."
            elif any(word in status for word in ("TOKEN", "MFA", "TWO_FACTOR", "OTP")):
                reason = "Interactive second-factor authentication is required and is not supported."
            elif code in (401, 403):
                reason = "Access denied. Check the account and administrator access restrictions."
            else:
                reason = "No authenticated session was established. Check the FortiGate administrator login log."
            self.module.fail_json(msg=f"FortiOS {path} (HTTP {code}, {status}): {reason}", **details)
        self.logout_request = ("POST", "/logout") if legacy else ("DELETE", path)

    def logout(self):
        """
        End only sessions created by this module, preserving the operation result.

        Input:
            None.

        Output:
            None. Attempt to close the session and clear its local credentials.
        """
        if self.logout_request:
            try:
                code, _ = self.send_request(*self.logout_request)
                if not 200 <= code < 300:
                    self.module.warn("FortiOS session logout was not confirmed.")
            except OSError:
                self.module.warn("FortiOS session logout failed.")
            finally:
                self.logout_request = None
                self.bearer = None
                self.cookies.clear()
                self.csrf = None

    def update_cookies(self, response):
        """
        Track session cookies and refresh the CSRF header after each response.

        Input:
            response: HTTP response carrying session and CSRF cookies.

        Output:
            None. Update the stored cookies and CSRF token.
        """
        for header in response.headers.get_all("Set-Cookie", []):
            cookie = SimpleCookie()
            try:
                cookie.load(header)
            except CookieError:
                continue
            for name, item in cookie.items():
                if item.value:
                    self.module.no_log_values.add(item.value)
                    self.cookies[name] = item.coded_value
                else:
                    self.cookies.pop(name, None)
                if name.lower().startswith(("ccsrftoken", "ccsrf_token")):
                    self.csrf = item.value

    def send_request(self, method, url, data=None):
        """
        Return the HTTP status and response bytes without following redirects.

        Input:
            method: HTTP request method.
            url: Request path including any query string.
            data: Optional payload to encode as JSON or login form data.

        Output:
            Pair containing the HTTP status code and raw response bytes.
        """
        p = self.module.params
        conn = HTTPSConnection(p["host"], p["port"], timeout=p["timeout"], context=self.context)
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.bearer:
            headers["Authorization"] = "Bearer " + self.bearer
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        if self.csrf:
            headers["X-CSRFTOKEN"] = self.csrf
        body = json.dumps(data) if data is not None else None
        if url == "/logincheck":
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            body = urlencode(data)
        try:
            conn.request(
                method,
                url,
                body=body,
                headers=headers,
            )
            response = conn.getresponse()
            if not p["access_token"]:
                self.update_cookies(response)
            return response.status, response.read()
        except ssl.SSLCertVerificationError:
            self.module.fail_json(msg="FortiGate TLS certificate verification failed.")
        except ssl.SSLError as exc:
            if self.logout_request == (method, url):
                raise
            reason = exc.reason or "TLS_ERROR"
            self.module.fail_json(
                msg=f"TLS connection to {p['host']}:{p['port']} failed ({reason}).",
                tls_error=reason,
            )
        except (HTTPException, ValueError) as exc:
            raise OSError("Invalid HTTPS request or response") from exc
        finally:
            conn.close()
