# Persistent implementation backlog

Checkpoint: version 0.1.0 core implemented and locally tested. Continue from the exact source commit and completion report rather than re-creating existing modules.

## Highest-value remaining validation

1. Run the configured CI matrix and resolve any Windows/macOS issues. Validate PowerShell installers and Windows process-tree termination on a real Windows host.
2. Install into an actual supported Antigravity workspace; verify skill/rule discovery, reload and behavior against the researched docs.
3. Execute Gemini CLI and Ollama adapter contract tests against authenticated/local providers with explicit request budgets; inspect real usage and error schemas.
4. Install verified GitHub and Playwright MCP releases and validate actual handshakes and permission boundaries. Current profiles are disabled configurations, not tested server connections.
5. Run long-duration scheduler/crash soak tests under an external supervisor and inspect disk growth and state retention.

## Deliberately not implemented yet

- Autonomous AI planning, agent role delegation, parallel shared-workspace writes, workload priorities and live quota-aware routing. The current execution engine accepts explicit command DAGs and serializes writes.
- Semantic embedding search, conversational model summarization, incremental range-only disk reads and model-quality evaluation. Current retrieval is lexical and hash-validated.
- Native Antigravity scheduler/control API integration. Current scheduling is independent and documented as such.
- Resident file watchers, webhook receivers, external failure notifications and durable cross-machine scheduling.
- Fully managed cloud/database/Google Workspace MCP installations or credentials. Avoid creating unverified configuration placeholders.
- Cloud deployment and database backup engines, automatic general-purpose rollback, system-wide dependency installers and automatic security-policy rewrites.
- Live CPU/RAM/token/cost dashboard, resource quotas enforced by OS, and measured comparisons against default Antigravity output quality.
- Formal schema support for arbitrary third-party skill metadata and independent task-quality validation of every skill. Current checks validate this package's known format and procedural sections.

These are scope gaps, not successful features. Implement them only with measurable value, documented interfaces, focused behavioral tests and appropriate real environments. Preserve zero model calls for deterministic operations. No numerical token/cost savings or production-readiness claim is justified by the current evidence.
