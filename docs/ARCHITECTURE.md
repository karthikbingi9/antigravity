# Architecture and contracts

## Layout

`agkit/core.py` owns project-local SQLite state, filesystem boundaries, redaction and the runner lock. `runner.py` validates and executes command DAGs. `schedule.py` produces durable task identities for clock slots. `context.py` handles retrieval and notes. `install.py` owns skill files through manifests. `models.py` contains optional provider boundaries. `integrations.py` validates MCP profiles; `utilities.py` implements offline helpers. `cli.py` connects these components. `agkit/assets` is included in built wheels, keeping installed packages self-contained.

## Workflow schema

```json
{
  "steps": [
    {
      "id": "build",
      "command": ["python", "build.py"],
      "cwd": ".",
      "depends_on": [],
      "outputs": ["report.json"],
      "timeout": 60,
      "retries": 1,
      "idempotent": true,
      "env_allow": []
    }
  ]
}
```

Commands are argv lists. Maximum 100 steps, timeout 3600 seconds per step, 5 retries. Output capture is polled against a 1 MiB limit; retained evidence is truncated to 16,000 bytes and redacted. Polling is not a hard kernel resource limit. Required outputs must be regular readable files under the project and below 100 MB. Their hashes are saved; altered completed outputs prevent silent reuse.

The default task key is a hash of the canonical workflow. Identical submissions intentionally reuse it. Use `--key new-run-id` for an intentional new execution. Key reuse with different commands is rejected. Never put credential values into a workflow: the canonical spec is stored locally. List environment variable names in `env_allow` if required.

The lock uses OS advisory locking and releases when the process exits. No stale PID guessing occurs. Step state is committed before execution and evidence after execution. A process crash leaves `running`; resume changes it to blocked unless `--recover` and `idempotent: true` both apply. Failed idempotent steps can be deliberately retried with recovery, within their per-resume retry allowance. Independent steps run serially in this release. Failure of one step blocks dependent steps but permits independent work. Status distinguishes completed, partial, failed, paused and blocked.

Pause is cooperative at step boundaries. Timeouts terminate the process group on POSIX; Windows uses `taskkill /T /F`, pending live Windows validation. Child processes deliberately detaching from the process group are outside this mechanism. This is local orchestration, not a container sandbox, autonomous AI planner or native Antigravity subagent API.

## Context and memory

File traversal excludes common VCS, dependency, state, key and environment paths; files over 512 KB, binary data, symlinks, more than 10,000 files or an aggregate 64 MB are omitted. Exclusions are conservative and can miss relevant files. Retrieval divides text into 60-line chunks, ranks by query-word overlap plus path matches, deduplicates file hashes and enforces a character budget. The cache saves redacted text, but files are still read and hashed to detect same-size edits. Warm timing is not guaranteed faster.

Notes are explicitly added, redacted, capped at 16,000 characters, deduplicated and expired after 1–365 days. Staleness compares an aggregate source fingerprint; it is coarse and may flag unrelated changes. This is searchable project knowledge, not persistent model hidden reasoning. Retention cleanup happens on note operations, not in a background daemon.

## Install ownership

Install preflights all target paths. Unmanaged collisions and edited managed files cause refusal. A manifest records content hashes. Updates install the current local checkout's assets; wrappers do not pull Git or choose a remote revision. Uninstall deletes only matching owned files; edited files survive. Installation keeps a pre-change snapshot. `agkit rollback` previews and `agkit rollback --apply` restores the previous install, provided no installed file has subsequently changed. Global agent configuration, trust settings and MCP permissions are not mutated.
