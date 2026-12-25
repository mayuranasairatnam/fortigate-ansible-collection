# Authentication and API access

[Back to README](../README.md)

## Required account and permissions

Grant the API user access to the required VDOM and endpoints. Report retrieval
uses monitor reads.

## Authentication methods

Both modules accept either an API token or a username and password.
Explicit session credentials take precedence over the environment token.
Do not pass `access_token` together with session credentials.

### Session login

```yaml
- name: Retrieve the saved report
  netauto.fortigate.upgrade_report:
    host: "{{ fortigate_host }}"
    username: "{{ fortigate_username }}"
    password: "{{ vault_fortigate_password }}"
    report_type: saved
```

Use Ansible Vault or a private password prompt. Each task opens its own session
and attempts logout after success or failure. The client uses the authentication
API and falls back to the legacy cookie login on HTTP 404 or 405. Interactive MFA is unsupported.
All modules automatically acknowledge the pre-login and post-login notices
during API session login. Set `acknowledge_disclaimer: false` to disable this
behavior. Check mode still opens a session.

### API token

Pass the API token through `FORTIOS_ACCESS_TOKEN` on the control node or set
`access_token: "{{ vault_fortios_token }}"` using an encrypted Ansible Vault
variable. Keep tokens out of source control and command history.

## Connection settings

Use `host` without a URL scheme. HTTPS defaults to port 443 and a 30-second
timeout. Override these values with `port` and `timeout`. Keep `validate_certs`
enabled and set `ca_path` to a local PEM bundle for a private CA.

The default VDOM is `root`. Set `vdom: global` only when the API operation
requires global scope.

## API endpoints

The report module queries `/api/v2/monitor/system/upgrade-report/`. Policy lookups use routing and firewall monitor endpoints and read matched policies under `/api/v2/cmdb/firewall/policy/`.

## Error handling and password protection

Keep session cookies, tokens and passwords out of diagnostic output. A TLS failure can occur before FortiOS checks credentials.

## Troubleshooting

For a missing report, check the selected report type and HTTP status in the [module reference](modules.md#upgrade-reports). For unexpected policy matches, verify the VDOM and inferred ingress interface.
