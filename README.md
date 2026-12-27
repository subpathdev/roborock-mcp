# roborock-mcp

An [MCP](https://modelcontextprotocol.io) server and Prometheus exporter for a Roborock vacuum
that is set up in the **Roborock app** (not Mi Home). It builds on
[python-roborock](https://github.com/Python-roborock/python-roborock) (Apache-2.0). The device is
not rooted or modified.

```mermaid
flowchart LR
  C["MCP client"] --> G["home agentgateway<br/>(authentication)"]
  G --> S["roborock-mcp :8000"]
  P["Prometheus"] -->|":9090/metrics"| S
  S -->|"LAN, TCP 58867"| V["vacuum"]
  S -->|"login, rooms, fallback"| R["Roborock cloud"]
```

## Tools

| Tool | What it does |
| :--- | :--- |
| `get_status` | State, battery, current or last run, errors, LAN or cloud |
| `get_consumables` | Wear of brushes, filter, sensors and dock parts |
| `get_history` | Totals and the last run |
| `list_rooms` | Room names as set in the Roborock app |
| `start` | Clean everything, or resume a paused run (whole home, rooms or zones) |
| `clean_rooms` | Clean only the named rooms; unknown names move nothing |
| `pause` | Pause the current run; says so if nothing runs |
| `return_to_dock` | Send it home |

The last four rows move a real robot. The exact schemas are in
[`api/mcp-tools.json`](api/mcp-tools.json).

## Supported models

Devices speaking protocol `1.0` (S, Q Revo, Qrevo, Saros and most older models). The Q7 and Q10
series (`B01`) are **not** implemented; `roborock-mcp devices` shows which one you have.

Commands go over the LAN (TCP 58867) when the vacuum is reachable there, and through the Roborock
cloud otherwise. The cloud is always needed for the login, the device list, finding the vacuum's
address and room names.

## Run it

Locally, with Python 3.13:

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.lock .
```

```bash
DATA_DIR=./data roborock-mcp login
```

```bash
DATA_DIR=./data roborock-mcp
```

MCP is then on `http://localhost:8000/mcp`, metrics on `http://localhost:9090/metrics`. Both
listen on all interfaces and have no authentication.

In the home cluster it is deployed from `subpathdev/smart-home`
(`apps/smart-home/roborock-mcp`), with the dashboard **Roborock** and the runbook
`docs/runbooks/roborock-mcp.md` there (sign-in in the pod, troubleshooting, removing access).

## Sign in

The account must be the one of the **Roborock app**.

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

Scrapes read the last poll and never talk to the vacuum. Readings are dropped when a poll fails.
Wear and totals are read every tenth poll.

| Metric | |
| :--- | :--- |
| `roborock_signed_in` | A Roborock login is stored |
| `roborock_up` | The last poll succeeded |
| `roborock_last_success_timestamp_seconds` | When it did |
| `roborock_poll_errors_total` | Failed polls |
| `roborock_info{name,model,protocol,firmware}` | The vacuum, always 1 |
| `roborock_state{state}` | 1 for the current state: idle, cleaning, returning, paused, charging, charged, dock_busy, updating, offline, error, unknown |
| `roborock_local_connection` | 1 over the LAN, 0 over the cloud |
| `roborock_battery_ratio` | 0 to 1 |
| `roborock_cleaning_time_seconds` | Current or last run |
| `roborock_cleaning_area_square_meters` | Current or last run |
| `roborock_error_code` | Robot error code, 0 is fine |
| `roborock_error{source,error}` | Present while the robot or dock reports an error |
| `roborock_consumable_remaining_ratio{part}` | Life left, 0 to 1 |
| `roborock_consumable_used_seconds{part}` | Brushes, filter, sensors, mop roller |
| `roborock_consumable_used_count{part}` | Dock parts counted in uses |
| `roborock_runs_total` | Runs ever |
| `roborock_run_seconds_total` | Cleaning time ever |
| `roborock_cleaned_area_square_meters_total` | Area ever cleaned |
| `roborock_last_run_start_timestamp_seconds` | Start of the last run |

## Code layout

| File in `src/roborock_mcp/` | |
| :--- | :--- |
| `domain.py` | Values, rules (what "start" means when paused, room names) and the ports |
| `adapter.py` | The ports on python-roborock |
| `login_store.py` | The login file |
| `device_cache.py` | The library's device cache, made safe to write and read |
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

## Licence

[Apache 2.0](LICENSE). python-roborock is Apache 2.0 too.
