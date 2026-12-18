# Optional integrations

Nothing in this directory is enabled by installation. Two MCP profiles are included; they are configuration examples for documented server binaries, not bundled or live-tested integrations.

## GitHub

Install an official `github-mcp-server` release after verifying its version and release integrity. The binary must be on PATH. Set `GITHUB_PERSONAL_ACCESS_TOKEN` in the environment that starts the host, with the narrowest repository permissions. The profile uses stdio, read-only mode and only repos/issues/pull_requests toolsets. No token value is written into JSON. Confirm the host propagates the intended environment locally.

Run `agkit mcp validate mcp/github-readonly.json`. It validates transport structure and checks executable availability; it does not authenticate or connect. Merge the reviewed server entry into your host's documented MCP configuration without overwriting existing servers, and deliberately change `disabled` to false. Use the host connection UI to validate the handshake. Reverse by disabling/removing that entry.

## Playwright

Install and pin a verified release of Microsoft's `@playwright/mcp` package in a dedicated environment. Ensure its `playwright-mcp` executable is on PATH and required browser binaries exist. The profile starts an isolated headless session, with no personal browser profile reuse. Validate with `agkit mcp validate mcp/playwright-isolated.json`, then deliberately configure it in the host. Browser automation is not a network-security sandbox: only visit authorized targets.

Filesystem/terminal operations already exist in most agent hosts, so this release avoids duplicating them with extra servers. Google Drive/Docs/Sheets, database, Kubernetes, cloud and additional MCP profiles are deferred until their exact implementations, permission scopes and live validation can be established. No generic placeholder server is presented as working.

## Model selection

Copy `examples/models.json`, set a real model name available in your own provider, adjust context-size and task tags, and enable the selected entry. The sample names are intentionally non-executable configuration placeholders; no default account/model is assumed.

```bash
agkit model route examples/models.json --complexity simple --characters 5000
```

Routing ranks enabled entries satisfying user-configured context/complexity/request constraints by priority and cost rank. It returns an ordered fallback list without invoking them. It does not discover live quotas or automatically decrement persistent billing budgets. Do not treat it as a live cost estimator.

For generation, write a separate JSON file containing the selected model object, then:

```bash
agkit model generate selected-model.json prompt.txt
agkit model generate selected-model.json prompt.txt --apply
```

Gemini CLI needs installation and authentication, and may incur usage/cost under your account. Its own tool permissions remain in effect. Ollama uses only `127.0.0.1:11434` and ignores proxy environment settings; the model must already be downloaded. No fallback request runs automatically. Validate responses before treating them as completed work. Live model calls were not made during testing.
