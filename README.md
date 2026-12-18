# AGKit — Antigravity enhancement toolkit

A local Python toolkit with 16 task-specific Agent Skills, reversible installation, durable command workflows, timezone-aware automation, context retrieval and project memory. Core runtime uses the Python standard library. **AGKit is an independent project; its CLI is not a native Antigravity command.**

This repository started with a single README. Version 0.1.0 implements and tests the core framework rather than claiming every aspirational integration is complete. See [completion report](docs/COMPLETION_REPORT.md), [compatibility research](docs/COMPATIBILITY.md) and [remaining backlog](docs/BACKLOG.md).

## Install

Requires Python 3.11+; Git is needed only to clone/update. Download or clone this repository first. Installation creates a repository-local `.venv`, installs the package, checks available tools and installs selected skills into the target project's `.agents/skills`. No Antigravity permissions or global settings are changed.

Windows PowerShell, from the cloned repository:

```powershell
.\install.ps1 -Project 'D:\KARTHIK' -Profile standard
.\.venv\Scripts\agkit.exe --project 'D:\KARTHIK' doctor
```

Linux/macOS:

```bash
bash install.sh /absolute/path/to/your/project standard
.venv/bin/agkit --project /absolute/path/to/your/project doctor
```

Windows installer also installs the `tzdata` package for IANA timezone support. Linux/macOS normally use the operating system timezone database. Python and Antigravity themselves are prerequisites, not downloaded by these scripts. Installing the Python package can contact PyPI for build requirements; models and MCP servers are never downloaded or enabled automatically.

For existing environments or custom profiles:

```bash
python -m pip install .
agkit --project /path/to/project install --profile custom --skills repo-audit debug-repair
agkit --project /path/to/project install --profile custom --skills repo-audit debug-repair --apply
```

Profiles: `minimal` (2 skills), `standard` (6), `full` (16), `custom` (explicit selection). All include two concise rules. Skills are packaged under `agkit/assets/skills`; keeping a single canonical copy avoids duplicate auto-loading. Reload skills or start a new conversation in your installed host as supported by its version.

## Practical commands

Global `--project` goes **before** the subcommand. Omit it to use the current directory.

```bash
agkit skills list
agkit optimize 'authentication callback failure' --budget 12000
agkit workflow validate examples/diagnostics.json
agkit workflow run examples/diagnostics.json                 # preview
agkit workflow run examples/diagnostics.json --apply         # execute trusted commands
agkit status
agkit task pause TASK_ID --apply
agkit task resume TASK_ID --apply
agkit task resume TASK_ID --apply --recover                  # idempotent recovery only
agkit automation create examples/daily.json --apply
agkit automation tick                                      # preview due slots
agkit automation tick --apply
agkit memory add 'API entry point is app/server.py; tests use unittest' --days 30
agkit memory search 'API'
agkit benchmark 'workflow recovery' --budget 12000
agkit backup --name before-change --apply
agkit restore .agkit/backups/before-change.zip               # preview
agkit dashboard
agkit mcp validate mcp/github-readonly.json
agkit uninstall                                            # preview
agkit uninstall --apply
```

The examples invoke `python -m agkit`. Activate the same virtual environment before running them, or replace `python` in a copied workflow with its absolute virtual-environment path. Workflows execute relative to the selected project, not to the JSON file.

Exit codes: `0` successful command/preview, `1` failed/partial/blocked workflow or failed validation, `2` input/environment error, `130` interrupted. JSON output is intended for both people and automation.

## What's implemented

| Component | Behavior |
|---|---|
| Skills and rules | 16 procedural skills with inputs, steps, outputs, dependencies, examples, recovery, security and validation; 2 rules |
| Orchestration | Validated command DAG, persistent SQLite steps, dependencies, timeouts, retries, pause/resume, artifact hashes |
| Scheduling | Once/daily/weekly/monthly, IANA zones, grace window, persisted slot deduplication, OS scheduler recipes |
| Context | Lexical chunk ranking, bounded character selection, content-hash cache, duplicate elimination and invalidation |
| Memory | Explicit notes, deduplication, retention, redaction and repository-change staleness detection |
| Models | Configured ranking and optional Gemini CLI / loopback Ollama calls; no automatic paid fallback |
| Installation | Four profiles, owned-file manifest, collision detection, previous-install snapshot, rollback and safe uninstall |
| Utilities | Inventory, duplicates, disk space, log error extraction, local port checks, filtered backup/restore |
| Integrations | Disabled GitHub read-only and Playwright isolated MCP profiles, configuration validator |
| Monitoring | JSON status and audit events, static escaped HTML dashboard; unavailable telemetry stays null |

## Safety and limits

Only run trusted workflows. `--apply` is consent to the exact command list, **not an OS sandbox**. Commands can modify files or access services using the process user's permissions. Use a disposable VM/container and least-privilege identity for untrusted work. Argv execution prevents implicit shell expansion, but an explicitly supplied shell/interpreter can still run arbitrary code.

The runner serializes work per project to prevent competing AGKit writes. It does not promise exactly-once external side effects: a crash after an external action but before checkpointing requires reconciliation. Interrupted non-idempotent steps remain blocked. Pausing takes effect at step boundaries. No automatic rollback of arbitrary shell commands is attempted.

Secret filtering is best-effort. Context retrieval and backups use conservative exclusions, not a proof that all sensitive content is absent. Review selected context before sending it externally. Backups are filtered source snapshots, not full disaster recovery backups.

## Documentation

- [Architecture and execution contract](docs/ARCHITECTURE.md)
- [Scheduling and operating-system setup](docs/SCHEDULING.md)
- [Integrations and model configuration](docs/INTEGRATIONS.md)
- [Security boundaries](SECURITY.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Measured completion report](docs/COMPLETION_REPORT.md)

Run `python -m unittest discover -s tests -v` and `python -m agkit validate`. CI defines a Linux/Windows/macOS and Python 3.11–3.13 matrix; configured CI is not the same as a completed cross-platform test run. See the report for checks actually executed.
