# Architecture

```mermaid
flowchart LR
  C["MCP client"] --> G["gateway<br/>(authentication)"]
  G --> M["mcp_server"]
  P["Prometheus"] --> X["metrics"]
  X --> Q["poller"]
  M --> D["domain<br/>VacuumService"]
  Q --> D
  D -- "Vacuum ports" --> A["adapter<br/>(python-roborock)"]
  A -- "LAN, TCP 58867" --> V["vacuum"]
  A -- "HTTPS, MQTT" --> R["Roborock cloud"]
  A --> L[("login and cache")]
```

## Layers

| File in `src/roborock_mcp/` | |
| :--- | :--- |
| `domain.py` | Values, rules and the ports; imports nothing about Roborock, MCP or Prometheus |
| `adapter.py`, `login_store.py` | The ports on python-roborock and the login file |
| `device_cache.py` | The library's device cache, made safe to write and read |
| `mcp_server.py` | MCP tools and their wire format |
| `poller.py`, `metrics.py` | Last readings and their Prometheus form |
| `__main__.py` | Wiring and the commands `serve`, `login`, `devices` |

## Decisions

- **Python on [python-roborock](https://github.com/Python-roborock/python-roborock)**
  (Apache 2.0, actively maintained). The Go libraries found were new and unused, so Go would have
  meant maintaining the device protocol ourselves.
- **LAN first, cloud as fallback.** Commands go over the LAN when the vacuum is reachable there.
  The cloud is always needed for sign-in, the device list, the vacuum's address and room names.
- **Scrapes don't reach the device.** A poller reads it every 30 s over the LAN (four times that
  over the cloud, which has request limits); wear and totals every tenth time.
- **No authentication of its own.** A gateway in front authenticates; nothing else may reach the
  MCP port.
- **"Start" resumes.** After a pause, a plain start would begin again with the whole home, so a
  paused room or zone run is resumed instead.
