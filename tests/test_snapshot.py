"""api/mcp-tools.json is what the lab catalog shows as this service's MCP API.

After changing a tool, rewrite it: UPDATE_SNAPSHOT=1 python -m pytest tests/test_snapshot.py
"""

import asyncio
import json
import os
from pathlib import Path

from fakes import FakeProvider

from roborock_mcp.domain import VacuumService
from roborock_mcp.mcp_server import build_server

SNAPSHOT = Path(__file__).parent.parent / "api" / "mcp-tools.json"


def test_tools_match_snapshot():
    server = build_server(VacuumService(FakeProvider()), "test")
    tools = sorted(asyncio.run(server.list_tools()), key=lambda tool: tool.name)
    wire = [tool.model_dump(mode="json", by_alias=True, exclude_none=True) for tool in tools]
    current = json.dumps(wire, indent=2, sort_keys=True) + "\n"
    if os.environ.get("UPDATE_SNAPSHOT"):
        SNAPSHOT.write_text(current)
    assert SNAPSHOT.read_text() == current
