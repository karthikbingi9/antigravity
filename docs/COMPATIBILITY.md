# Compatibility research

Primary sources inspected on 2026-12-17 and 2026-12-18. Product behavior can change; compare these sources against the host version you install. Documentation review is not live host certification.

| Source | Implementation decision |
|---|---|
| [Antigravity skills](https://antigravity.google/docs/skills/) | Install project skills in `.agents/skills/<name>/SKILL.md`; keep each skill under the documented preload size ceiling |
| [Antigravity rules](https://antigravity.google/docs/rules/) | Use explicit `trigger: always_on` / `model_decision` metadata in `.agents/rules/*.md` |
| [Workflow migration](https://antigravity.google/docs/migration/workflows-to-skills/) | Store agent procedures as skills; AGKit command workflow JSON is an independent format |
| [Antigravity MCP](https://antigravity.google/docs/mcp/) | Optional `mcpServers` profiles with stdio commands, disabled until deliberately configured |
| [Agent Skills specification](https://agentskills.io/specification) | Required name and description frontmatter; matching lowercase hyphenated directories |
| [Gemini CLI headless](https://geminicli.com/docs/cli/headless/) | Explicit `-p`, `-m`, `--output-format json` adapter; preserve host approval policy |
| [Ollama generate API](https://docs.ollama.com/api/generate) | Explicit local POST `/api/generate`, nonstreaming response and timeout |
| [MCP specification](https://modelcontextprotocol.io/specification/2025-11-25) | Do not invent an MCP transport or claim an untested server handshake |
| [GitHub MCP](https://github.com/github/github-mcp-server) | Read-only, restricted toolset optional local binary profile |
| [Playwright MCP](https://github.com/microsoft/playwright-mcp) | Optional isolated headless browser profile with a preinstalled executable |

Antigravity documentation describes native automation and orchestration features, but AGKit does not write undocumented scheduler databases or control host model routing. This release's scheduler is an independent CLI tick. No claim is made that AGKit replaces native `/schedule`, `/automation`, host orchestration or Gemini CLI routing. Host-specific native automation can invoke trusted AGKit commands through supported terminal actions after local verification.

Python/Linux execution was available. Antigravity, Gemini CLI, Ollama, Windows and macOS live environments were not available for this implementation session. Provider schemas and paths were researched; provider execution, host discovery and OS-specific scripts remain unverified until exercised there.
