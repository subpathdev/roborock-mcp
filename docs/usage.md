# Setup and use

## Run locally

With Python 3.13:

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.lock .
```

```bash
DATA_DIR=./data roborock-mcp login
```

```bash
DATA_DIR=./data roborock-mcp
```

MCP is on `http://localhost:8000/mcp`, metrics on `http://localhost:9090/metrics`, liveness on
`/healthz`. Both ports listen on all interfaces without authentication.

The image is `ghcr.io/subpathdev/roborock-mcp:<version>`; it keeps its data in `/data`.

## Sign in

`roborock-mcp login` asks for the e-mail address of the Roborock app account and then for the code
Roborock mails. No password is asked or stored. The account tokens are written to
`$DATA_DIR/login.json` (mode 0600), and a running server picks them up without a restart.

`roborock-mcp devices` lists name, model and protocol.

## Configuration

| Variable | Default | |
| :--- | :--- | :--- |
| `DATA_DIR` | `/data` | Login and device cache |
| `ROBOROCK_DEVICE` | | Device name, needed only with several vacuums |
| `MCP_PORT` | `8000` | MCP (Streamable HTTP) |
| `METRICS_PORT` | `9090` | Prometheus |
| `POLL_SECONDS` | `30` | At least 10; four times that over the cloud |

## When something is wrong

| Symptom | Meaning |
| :--- | :--- |
| "Not signed in" or "login has expired" | Run `roborock-mcp login` |
| "is not supported yet" | A `B01` model (Q7, Q10) |
| "The vacuum did not answer" | Off or offline in the Roborock app, or the cloud is unreachable |
| Always over the cloud | TCP 58867 to the vacuum is blocked |

## Releases

Commits follow [Conventional Commits](https://www.conventionalcommits.org). A merge to `main` with
a `feat:` or `fix:` commit publishes the next version: image, tag and GitHub release.
