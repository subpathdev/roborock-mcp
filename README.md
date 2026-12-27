# roborock-mcp

An [MCP](https://modelcontextprotocol.io) server and Prometheus exporter for a Roborock vacuum
that is set up in the **Roborock app** (not Mi Home). It builds on
[python-roborock](https://github.com/Python-roborock/python-roborock) (Apache-2.0). The device is
not rooted or modified.

## Tools

| Tool | What it does |
| :--- | :--- |
| `get_status` | State, battery, current or last run, errors, LAN or cloud |
| `get_consumables` | Wear of brushes, filter, sensors and dock parts |
| `get_history` | Totals and the last run |
| `list_rooms` | Room names as set in the Roborock app |
| `start` | Clean everything, or resume a paused run (whole home, rooms or zones) |
| `clean_rooms` | Clean only the named rooms; unknown names move nothing |
| `pause`, `return_to_dock` | |

## Supported models

Devices speaking protocol `1.0` (S, Q Revo, Qrevo, Saros and most older models). The Q7 and Q10
series (`B01`) are **not** implemented; `roborock-mcp devices` shows which one you have.

Commands go over the LAN (TCP 58867) when the vacuum is reachable there, and through the Roborock
cloud otherwise. The cloud is always needed for the login, the device list, finding the vacuum's
address and room names.

## Sign in

```bash
roborock-mcp login    # e-mail address, then the code Roborock mails; no password
roborock-mcp devices  # name, model, protocol
```

The account tokens are stored in `$DATA_DIR/login.json` (mode 0600). The running server picks up
a new login without a restart.

## Configuration

| Variable | Default | |
| :--- | :--- | :--- |
| `DATA_DIR` | `/data` | Login and device cache |
| `ROBOROCK_DEVICE` | | Device name, needed only with several vacuums |
| `MCP_PORT` | `8000` | MCP (Streamable HTTP) on `/mcp`, `/healthz` |
| `METRICS_PORT` | `9090` | Prometheus `/metrics` |
| `POLL_SECONDS` | `30` | Status poll over the LAN; four times that over the cloud |

The MCP port has **no authentication of its own**: only an authenticating gateway may reach it.

## Metrics

`roborock_signed_in`, `roborock_up`, `roborock_last_success_timestamp_seconds`,
`roborock_poll_errors_total`, `roborock_info{name,model,protocol,firmware}`,
`roborock_state{state}`, `roborock_local_connection`, `roborock_battery_ratio`,
`roborock_cleaning_time_seconds`, `roborock_cleaning_area_square_meters`, `roborock_error_code`,
`roborock_error{source,error}`, `roborock_consumable_remaining_ratio{part}`,
`roborock_consumable_used_seconds{part}`, `roborock_consumable_used_count{part}`,
`roborock_runs_total`, `roborock_run_seconds_total`,
`roborock_cleaned_area_square_meters_total`, `roborock_last_run_start_timestamp_seconds`.

## Code layout

| File in `src/roborock_mcp/` | |
| :--- | :--- |
| `domain.py` | Values, rules (what "start" means when paused, room names) and the ports |
| `adapter.py` | The ports on python-roborock |
| `login_store.py` | The login file |
| `poller.py`, `metrics.py` | Last readings and their Prometheus form |
| `mcp_server.py` | MCP tools and their wire format |
| `__main__.py` | Wiring, `serve`, `login`, `devices` |

## Development

```bash
podman run --rm -v "$PWD":/src:Z -w /src python:3.13-slim sh -c \
  'pip install -q -r requirements.lock . pytest ruff mypy && ruff check . && ruff format --check . && mypy --python-executable $(which python) && python -m pytest -q -p no:cacheprovider'
```

`requirements.lock` pins the runtime dependencies of the image; Renovate updates it.

Commits follow [Conventional Commits](https://www.conventionalcommits.org) (checked on every PR).
A merge to `main` with a `feat:` or `fix:` commit releases: the next version from the commits, the
image `ghcr.io/subpathdev/roborock-mcp:<version>`, a tag and a GitHub release.
