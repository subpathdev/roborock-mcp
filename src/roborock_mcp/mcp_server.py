"""The MCP transport: tools over the domain service."""

from __future__ import annotations

from collections.abc import Awaitable
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response

from .domain import History, Status, VacuumError, VacuumService, Wear

_READ = ToolAnnotations(read_only_hint=True, open_world_hint=False)
# Moves a robot around the flat.
_CONTROL = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)

_INSTRUCTIONS = (
    "Control of the robot vacuum at home. start, pause, return_to_dock and clean_rooms move a "
    "real robot: only call them when the user asks for it."
)


async def _answer[T](result: Awaitable[T]) -> T:
    try:
        return await result
    except VacuumError as err:
        raise ToolError(str(err)) from err


def status_wire(status: Status) -> dict[str, Any]:
    return {
        "state": status.state.value,
        "detail": status.detail,
        "battery_percent": status.battery_percent,
        "clean_minutes": _minutes(status.clean_seconds),
        "clean_area_m2": status.clean_area_m2,
        "fan_speed": status.fan_speed,
        "error": status.error,
        "dock_error": None if status.dock_error == "ok" else status.dock_error,
        "connection": "lan" if status.local else "cloud",
    }


def wear_wire(wear: Wear) -> dict[str, Any]:
    return {
        "part": wear.part.value,
        "remaining_percent": round(wear.remaining_ratio * 100),
        "used": wear.used,
        "replace_after": wear.limit,
        "unit": wear.unit.value,
    }


def history_wire(history: History) -> dict[str, Any]:
    last = history.last
    return {
        "runs": history.runs,
        "total_hours": None if history.seconds is None else round(history.seconds / 3600, 1),
        "total_area_m2": history.area_m2,
        "last_run": None
        if last is None
        else {
            "started": None if last.started is None else last.started.isoformat(),
            "minutes": _minutes(last.seconds),
            "area_m2": last.area_m2,
            "completed": last.completed,
        },
    }


def _minutes(seconds: int | None) -> int | None:
    return None if seconds is None else round(seconds / 60)


def build_server(service: VacuumService, version: str) -> MCPServer:
    server = MCPServer("roborock", instructions=_INSTRUCTIONS, version=version)

    @server.tool(annotations=_READ)
    async def get_status() -> dict[str, Any]:
        """State, battery, current or last run and errors of the vacuum."""
        return status_wire(await _answer(service.status()))

    @server.tool(annotations=_READ)
    async def get_consumables() -> list[dict[str, Any]]:
        """Wear of brushes, filter, sensors and dock parts."""
        return [wear_wire(wear) for wear in await _answer(service.wear())]

    @server.tool(annotations=_READ)
    async def get_history() -> dict[str, Any]:
        """Totals and the last cleaning run."""
        return history_wire(await _answer(service.history()))

    @server.tool(annotations=_READ)
    async def list_rooms() -> list[str]:
        """Rooms that clean_rooms accepts."""
        return [room.name for room in await _answer(service.rooms())]

    @server.tool(annotations=_CONTROL)
    async def start() -> str:
        """Start cleaning the whole home, or resume a paused run."""
        return await _answer(service.start())

    @server.tool(annotations=_CONTROL)
    async def clean_rooms(rooms: list[str]) -> str:
        """Clean only these rooms; names as list_rooms returns them."""
        return await _answer(service.clean_rooms(rooms))

    @server.tool(annotations=_CONTROL)
    async def pause() -> str:
        """Pause the current run."""
        return await _answer(service.pause())

    @server.tool(annotations=_CONTROL)
    async def return_to_dock() -> str:
        """Send the vacuum back to its dock."""
        return await _answer(service.return_to_dock())

    @server.custom_route("/healthz", methods=["GET"])
    async def healthz(_: Request) -> Response:
        # Liveness only: a sleeping vacuum or a missing login must not restart the pod.
        return PlainTextResponse("ok")

    return server
