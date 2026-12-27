# CLAUDE.md

Instructions for coding agents in **roborock-mcp**: the MCP server and Prometheus exporter for a
Roborock vacuum (Python on python-roborock).

- **Layers:** `domain.py` holds the values, rules (`VacuumService`) and ports and imports no
  Roborock, MCP or Prometheus code. `adapter.py` and `login_store.py` implement the ports;
  `mcp_server.py` and `metrics.py` are the transports and map to their own wire formats.
- Frozen dataclasses and enums instead of loose dicts and strings; values validate themselves.
  The time comes from an injected clock.
- **Never move the real robot** (`start`, `clean_rooms`, `pause`, `return_to_dock`) without
  Jan's OK. Tests use `tests/fakes.py`.
- Login tokens and device keys are secrets: never log them, print them or put them in tests.
- A changed tool needs a new `api/mcp-tools.json` (`UPDATE_SNAPSHOT=1`), the README table and
  the gateway's tool allow-list in `smart-home` (`apps/smart-home/agentgateway/auth.yaml`).
- A changed metric needs the README and the dashboard `grafana/dashboards/roborock.json` in
  `smart-home`.
- Before handing over: the container command under "Development" in the README.
- `docs/` is the TechDocs site: keep it in step with the README. This repo is public, so no
  host names, addresses or other details of the home lab in it.
- Conventional Commits; a `feat:` or `fix:` on `main` releases.
- Technical text in English. Changes land through a pull request; never merge without Jan's OK.
