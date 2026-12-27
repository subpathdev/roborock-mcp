"""The vacuum as this service sees it: values, rules and the ports it needs.

Nothing here knows about Roborock's protocols, MCP or Prometheus.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol


class VacuumError(Exception):
    """Base of all errors with a message that may be shown to the user."""


class NotSignedIn(VacuumError):
    """No usable Roborock login."""


class Unsupported(VacuumError):
    """The device or this request is not supported."""


class Unavailable(VacuumError):
    """The vacuum or the Roborock cloud did not answer."""


class InvalidRequest(VacuumError):
    """The request names something that does not exist."""


class State(StrEnum):
    IDLE = "idle"
    CLEANING = "cleaning"
    RETURNING = "returning"
    PAUSED = "paused"
    CHARGING = "charging"
    CHARGED = "charged"
    DOCK_BUSY = "dock_busy"  # emptying the bin, washing the mop, ...
    UPDATING = "updating"
    OFFLINE = "offline"
    ERROR = "error"
    UNKNOWN = "unknown"


class Unfinished(StrEnum):
    """What a paused run was doing, because each kind is resumed differently."""

    NOTHING = "nothing"
    EVERYTHING = "everything"
    ZONES = "zones"
    ROOMS = "rooms"


class Part(StrEnum):
    MAIN_BRUSH = "main_brush"
    SIDE_BRUSH = "side_brush"
    FILTER = "filter"
    SENSORS = "sensors"
    MOP_ROLLER = "mop_roller"
    STRAINER = "strainer"
    CLEANING_BRUSH = "cleaning_brush"
    DUST_COLLECTION = "dust_collection"


class WearUnit(StrEnum):
    SECONDS = "seconds"
    USES = "uses"


@dataclass(frozen=True)
class DeviceInfo:
    name: str
    model: str
    protocol: str
    firmware: str


@dataclass(frozen=True)
class Status:
    state: State
    detail: str  # the device's own, finer state name
    battery_percent: int | None
    clean_seconds: int | None  # of the current or last run
    clean_area_m2: float | None
    fan_speed: str | None
    error: str | None
    error_code: int
    dock_error: str | None
    unfinished: Unfinished
    local: bool  # reached over the LAN, not the cloud


@dataclass(frozen=True)
class Wear:
    part: Part
    used: int
    limit: int
    unit: WearUnit

    def __post_init__(self) -> None:
        if self.used < 0 or self.limit <= 0:
            raise ValueError(f"invalid wear: {self.used}/{self.limit}")

    @property
    def remaining_ratio(self) -> float:
        return max(0.0, (self.limit - self.used) / self.limit)


@dataclass(frozen=True)
class Run:
    started: datetime | None
    seconds: int | None
    area_m2: float | None
    completed: bool | None


@dataclass(frozen=True)
class History:
    runs: int | None
    seconds: int | None
    area_m2: float | None
    last: Run | None


@dataclass(frozen=True)
class Room:
    id: int
    name: str


class Vacuum(Protocol):
    """One vacuum. Every method may raise VacuumError."""

    def info(self) -> DeviceInfo: ...

    async def status(self) -> Status: ...

    async def wear(self) -> Sequence[Wear]: ...

    async def history(self) -> History: ...

    async def rooms(self) -> Sequence[Room]: ...

    async def start(self) -> None: ...

    async def resume_zones(self) -> None: ...

    async def resume_rooms(self) -> None: ...

    async def pause(self) -> None: ...

    async def dock(self) -> None: ...

    async def clean_rooms(self, ids: Sequence[int]) -> None: ...


class VacuumProvider(Protocol):
    async def get(self) -> Vacuum:
        """The vacuum of the signed-in account; raises NotSignedIn and friends."""
        ...


class VacuumService:
    """The use cases. Commands answer with a sentence saying what was done."""

    def __init__(self, provider: VacuumProvider) -> None:
        self._provider = provider

    async def info(self) -> DeviceInfo:
        return (await self._provider.get()).info()

    async def status(self) -> Status:
        return await (await self._provider.get()).status()

    async def wear(self) -> Sequence[Wear]:
        return await (await self._provider.get()).wear()

    async def history(self) -> History:
        return await (await self._provider.get()).history()

    async def rooms(self) -> Sequence[Room]:
        return await (await self._provider.get()).rooms()

    async def start(self) -> str:
        vacuum = await self._provider.get()
        status = await vacuum.status()
        if status.state is State.CLEANING:
            return "Already cleaning."
        # "start" after a pause would begin again with the whole home.
        if status.unfinished is Unfinished.ROOMS:
            await vacuum.resume_rooms()
            return "Resumed the room cleaning."
        if status.unfinished is Unfinished.ZONES:
            await vacuum.resume_zones()
            return "Resumed the zone cleaning."
        await vacuum.start()
        if status.unfinished is Unfinished.EVERYTHING:
            return "Resumed cleaning."
        return "Started cleaning."

    async def pause(self) -> str:
        vacuum = await self._provider.get()
        status = await vacuum.status()
        if status.state not in (State.CLEANING, State.RETURNING):
            return f"Nothing to pause: the vacuum is {status.state.value}."
        await vacuum.pause()
        return "Paused."

    async def return_to_dock(self) -> str:
        vacuum = await self._provider.get()
        status = await vacuum.status()
        if status.state in (State.CHARGING, State.CHARGED, State.DOCK_BUSY):
            return "Already in the dock."
        if status.state is State.RETURNING:
            return "Already on the way to the dock."
        await vacuum.dock()
        return "Returning to the dock."

    async def clean_rooms(self, names: Sequence[str]) -> str:
        if not names:
            raise InvalidRequest("Name at least one room.")
        vacuum = await self._provider.get()
        known = await vacuum.rooms()
        if not known:
            raise Unsupported("The vacuum reports no rooms. Name the rooms in the Roborock app.")
        chosen: dict[int, str] = {}
        for name in names:
            matches = [room for room in known if room.name.casefold() == name.strip().casefold()]
            if not matches:
                available = ", ".join(sorted(room.name for room in known))
                raise InvalidRequest(f"No room called {name!r}. Rooms: {available}.")
            chosen.update({room.id: room.name for room in matches})
        await vacuum.clean_rooms(list(chosen))
        return f"Started cleaning: {', '.join(chosen.values())}."
