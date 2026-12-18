# Security policy and boundaries

Report security problems privately to the repository owner before posting exploit details publicly. Do not include credentials in issues.

- Trusted-workflow boundary: command arrays are not a sandbox. Child processes run as the invoking user and can access their environment, home directory, filesystem and network. Use VM/container isolation for untrusted commands. `env_allow` reduces accidental environment propagation but cannot prevent filesystem credential access.
- Filesystem boundary: managed paths reject traversal, absolute paths, symlinks, Windows drive/alternate-stream syntax and backslash ambiguity. Restore rejects excluded internal directories, archive symlinks, oversized archives and overwriting changed files. This does not defend against another hostile local process racing filesystem operations.
- Secrets: common token/key/password patterns are redacted from logs, cached text and notes. This is heuristic, not comprehensive DLP. Arbitrary encoded/unknown secrets may pass. Never place secrets in workflow command strings or model prompts. SQLite stores trusted workflow specs verbatim. Backups do not redact source content.
- Resource limits: timeouts, bounded retained logs, file/aggregate context bounds, max step/retry counts and archive limits are enforced at application level. They are not hard CPU/RAM/disk quotas. Use cgroups, containers or OS job controls for stronger enforcement.
- Replay: no automatic replay of interrupted non-idempotent steps. Idempotence is declared by the workflow author and cannot be proven by the toolkit. A crash after an external effect may require human reconciliation.
- Integrations: MCP profiles default disabled. Verify and pin external binaries/packages, credentials and permissions before enabling. Only selected tools should load. No keys or paid model calls are provisioned automatically.
- Integrity: compare the desired Git commit before installation/update. Never disable TLS checks to work around certificate failures; fix the trust chain or use an authorized connector. Updates install the current local checkout, not arbitrary remote code.
- Data: `.agkit` is private local state and ignored by Git. Directory permissions are best-effort on Windows; review ACLs. The HTML dashboard is a local escaped snapshot, not an authenticated network service.

Tests exercise traversal, restore safety, user-file preservation, redaction, environment filtering and replay behavior. They are not a full penetration test, independent audit or proof of production security.
