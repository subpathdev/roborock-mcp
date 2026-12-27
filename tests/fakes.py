from dataclasses import replace

from roborock_mcp.domain import (
    DeviceInfo,
    History,
    Part,
    Room,
    State,
    Status,
    Unfinished,
    VacuumError,
    Wear,
    WearUnit,
)


def status(**changes) -> Status:
    base = Status(
        state=State.CHARGED,
        detail="charging_complete",
        battery_percent=100,
        clean_seconds=1800,
        clean_area_m2=42.5,
        fan_speed="balanced",
        error=None,
        error_code=0,
        dock_error=None,
        unfinished=Unfinished.NOTHING,
        local=True,
    )
    return replace(base, **changes)


class FakeVacuum:
    def __init__(self, current: Status | None = None, rooms=None) -> None:
        self.current = current or status()
        self.room_list = [Room(16, "Kitchen"), Room(17, "Office")] if rooms is None else rooms
        self.commands: list = []

    def info(self):
        return DeviceInfo("Robbie", "roborock.vacuum.test", "1.0", "02.00")

    async def status(self):
        return self.current

    async def wear(self):
        return [Wear(Part.FILTER, 270000, 540000, WearUnit.SECONDS)]

    async def history(self):
        return History(runs=3, seconds=7200, area_m2=120.0, last=None)

    async def rooms(self):
        return self.room_list

    async def start(self):
        self.commands.append("start")

    async def resume_zones(self):
        self.commands.append("resume_zones")

    async def resume_rooms(self):
        self.commands.append("resume_rooms")

    async def pause(self):
        self.commands.append("pause")

    async def dock(self):
        self.commands.append("dock")

    async def clean_rooms(self, ids):
        self.commands.append(("clean_rooms", list(ids)))


class FakeProvider:
    def __init__(self, vacuum: FakeVacuum | None = None, error: VacuumError | None = None) -> None:
        self.vacuum = vacuum or FakeVacuum()
        self.error = error

    async def get(self):
        if self.error:
            raise self.error
        return self.vacuum
