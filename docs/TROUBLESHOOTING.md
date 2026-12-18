# Troubleshooting

| Symptom | Check and remedy |
|---|---|
| `agkit` not found | Activate `.venv` or use the full executable path; `python -m agkit` works in the installed environment |
| `Python 3.11+ required` | Install a supported Python; installers do not replace system Python |
| `venv` unavailable on Linux | Install your distribution's Python venv package through its documented package manager |
| Unknown timezone | Install `tzdata` in the same environment; verify the IANA name, e.g. `Asia/Kolkata` |
| Antigravity not detected | GUI-only installs may not add a command to PATH; verify host startup and active skill list directly |
| Skills not loaded | Confirm `.agents/skills/<name>/SKILL.md` under the actual workspace; check host version and supported reload action |
| Unmanaged or edited file | Preserve and compare the existing file; AGKit deliberately refuses to overwrite it |
| Another runner owns project | Inspect the running task/process; wait for it to end. OS locks release on process exit |
| Interrupted task blocked | Inspect real effects. Only explicitly idempotent steps qualify for `task resume ID --apply --recover` |
| Completed output changed | Reconcile the output and submit an intentional new task key; completed evidence is not silently discarded |
| Scheduled job did not run | Check timezone, registration time, grace window, host availability and OS tick job logs |
| External model failed | Verify installation, authentication, configured model name, quota and provider permission policy; no automatic fallback incurs costs |
| MCP profile validates but is unavailable | Validation is structural; install the binary and verify authentication/handshake in the host |
| Git TLS certificate error | Repair the certificate trust chain or use an authorized connector; do not turn off certificate verification |

`agkit doctor` reports available executable paths and packaged-skill validation. It does not silently repair system dependencies. `agkit status` provides task states and recent audit events. Source backup restoration restores missing files and refuses conflicting edits. `agkit rollback` restores the last managed installation snapshot only if installed files remain unchanged.
