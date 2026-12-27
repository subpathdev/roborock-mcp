"""Poller, metrics, and one end-to-end run over MCP and HTTP."""

import asyncio
import socket
from datetime import UTC, datetime

import uvicorn
from fakes import FakeProvider, FakeVacuum, status
from mcp.client.client import Client
from prometheus_client import CollectorRegistry, generate_latest

from roborock_mcp.domain import NotSignedIn, State, Unavailable, VacuumService
from roborock_mcp.mcp_server import build_server
from roborock_mcp.metrics import SnapshotCollector
from roborock_mcp.poller import Poller

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def scrape(poller: Poller) -> str:
    registry = CollectorRegistry()
    registry.register(SnapshotCollector(lambda: poller.snapshot))
    return generate_latest(registry).decode()


def test_metrics_follow_the_poller():
    provider = FakeProvider(FakeVacuum(status(error="lidar_blocked", error_code=1)))
    poller = Poller(VacuumService(provider), 30, lambda: NOW)

    asyncio.run(poller.poll())
    text = scrape(poller)
    for line in (
        "roborock_up 1.0",
        "roborock_battery_ratio 1.0",
        'roborock_state{state="charged"} 1.0',
        'roborock_state{state="cleaning"} 0.0',
        'roborock_error{error="lidar_blocked",source="robot"} 1.0',
        'roborock_consumable_remaining_ratio{part="filter"} 0.5',
        "roborock_runs_total 3.0",
        'model="roborock.vacuum.test"',
    ):
        assert line in text
    assert poller.delay() == 30

    provider.error = Unavailable("gone")
    asyncio.run(poller.poll())
    text = scrape(poller)
    assert "roborock_up 0.0" in text and "roborock_poll_errors_total 1.0" in text
    assert "roborock_battery_ratio " not in text  # stale readings are dropped
    assert poller.delay() == 120

    provider.error = NotSignedIn("no login")
    asyncio.run(poller.poll())
    assert "roborock_signed_in 0.0" in scrape(poller)


def test_end_to_end_over_http():
    vacuum = FakeVacuum(status(state=State.CLEANING))
    provider = FakeProvider(vacuum)
    app = build_server(VacuumService(provider), "test").streamable_http_app(
        stateless_http=True, host="0.0.0.0"
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    async def scenario():
        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
        )
        serving = asyncio.create_task(server.serve())
        while not server.started:  # noqa: ASYNC110  (uvicorn has no event for this)
            await asyncio.sleep(0.01)
        try:
            async with Client(f"http://127.0.0.1:{port}/mcp") as client:
                tools = {tool.name: tool for tool in (await client.list_tools()).tools}
                assert set(tools) == {
                    "get_status",
                    "get_consumables",
                    "get_history",
                    "list_rooms",
                    "start",
                    "clean_rooms",
                    "pause",
                    "return_to_dock",
                }
                assert tools["get_status"].annotations.read_only_hint
                assert not tools["start"].annotations.read_only_hint
                result = await client.call_tool("get_status", {})
                assert result.structured_content["state"] == "cleaning"
                assert not (await client.call_tool("pause", {})).is_error
                bad = await client.call_tool("clean_rooms", {"rooms": ["Attic"]})
                assert bad.is_error and "Rooms: Kitchen, Office" in bad.content[0].text
                provider.error = NotSignedIn("Not signed in to Roborock.")
                signed_out = await client.call_tool("start", {})
                assert signed_out.is_error and "Not signed in" in signed_out.content[0].text
        finally:
            server.should_exit = True
            await serving

    asyncio.run(scenario())
    assert vacuum.commands == ["pause"]
