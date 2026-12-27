"""The domain's ports on top of python-roborock.

Only the "V1" devices (S, Q Revo, Qrevo, Saros and most older models) are
implemented. They are controlled over the LAN when reachable, with the Roborock
cloud as fallback.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any

from roborock.data import UserData
from roborock.data.v1.v1_code_mappings import RoborockInCleaning, RoborockStateCode
from roborock.devices.device import RoborockDevice
from roborock.devices.device_manager import DeviceManager, UserParams, create_device_manager
from roborock.devices.file_cache import FileCache
from roborock.exceptions import RoborockException, RoborockInvalidCredentials
from roborock.roborock_typing import RoborockCommand

from .device_cache import open_cache
from .domain import (
    DeviceInfo,
    History,
    NotSignedIn,
    Part,
    Room,
    Run,
    State,
    Status,
    Unavailable,
    Unfinished,
    Unsupported,
    Vacuum,
    Wear,
    WearUnit,
)
from .login_store import LoginStore

_LOGGER = logging.getLogger(__name__)

_STATES = {
    State.IDLE: ("starting", "idle", "charger_disconnected"),
    State.CLEANING: (
        "remote_control_active",
        "cleaning",
        "manual_mode",
        "spot_cleaning",
        "going_to_target",
        "zoned_cleaning",
        "segment_cleaning",
        "mapping",
        "patrol",
        "robot_status_mopping",
        "clean_mop_cleaning",
        "clean_mop_mopping",
        "segment_mopping",
        "segment_clean_mop_cleaning",
        "segment_clean_mop_mopping",
        "zoned_mopping",
        "zoned_clean_mop_cleaning",
        "zoned_clean_mop_mopping",
    ),
    State.RETURNING: ("returning_home", "docking"),
    State.PAUSED: ("paused",),
    State.CHARGING: ("charging",),
    State.CHARGED: ("charging_complete",),
    State.DOCK_BUSY: (
        "emptying_the_bin",
        "washing_the_mop",
        "washing_the_mop_2",
        "going_to_wash_the_mop",
        "attaching_the_mop",
        "detaching_the_mop",
        "air_drying_stopping",
        "back_to_dock_washing_duster",
    ),
    State.UPDATING: ("updating", "shutting_down"),
    State.OFFLINE: ("device_offline",),
    State.ERROR: ("error", "charging_problem"),
}
_STATE_BY_NAME = {name: state for state, names in _STATES.items() for name in names}

_UNFINISHED = {
    RoborockInCleaning.global_clean_not_complete: Unfinished.EVERYTHING,
    RoborockInCleaning.zone_clean_not_complete: Unfinished.ZONES,
    RoborockInCleaning.segment_clean_not_complete: Unfinished.ROOMS,
    RoborockInCleaning.segment_zone_clean_not_complete: Unfinished.ROOMS,
}


def to_state(code: RoborockStateCode | None) -> State:
    return State.UNKNOWN if code is None else _STATE_BY_NAME.get(code.name, State.UNKNOWN)


def to_status(status: Any, local: bool) -> Status:
    error_code = int(status.error_code or 0)
    dock_error = status.dock_error_status
    state = to_state(status.state)
    return Status(
        state=state,
        detail=status.state.name if status.state is not None else "unknown",
        battery_percent=status.battery,
        clean_seconds=status.clean_time,
        clean_area_m2=status.square_meter_clean_area,
        fan_speed=status.fan_speed_name,
        error=status.error_code.name if error_code else None,
        error_code=error_code,
        dock_error=dock_error.name if dock_error else None,
        # The flag stays set while the robot cleans; only a paused run can be resumed.
        unfinished=(
            _UNFINISHED.get(status.in_cleaning, Unfinished.NOTHING)
            if state is not State.CLEANING
            else Unfinished.NOTHING
        ),
        local=local,
    )


def to_wear(consumable: Any) -> list[Wear]:
    seconds, uses = WearUnit.SECONDS, WearUnit.USES
    fields = (
        (Part.MAIN_BRUSH, seconds, "main_brush_work_time", "main_brush_time_left"),
        (Part.SIDE_BRUSH, seconds, "side_brush_work_time", "side_brush_time_left"),
        (Part.FILTER, seconds, "filter_work_time", "filter_time_left"),
        (Part.SENSORS, seconds, "sensor_dirty_time", "sensor_time_left"),
        (Part.MOP_ROLLER, seconds, "moproller_work_time", "mop_roller_time_left"),
        (Part.STRAINER, uses, "strainer_work_times", "strainer_time_left"),
        (Part.CLEANING_BRUSH, uses, "cleaning_brush_work_times", "cleaning_brush_time_left"),
        (Part.DUST_COLLECTION, uses, "dust_collection_work_times", "dust_collection_time_left"),
    )
    wear = []
    for part, unit, used_field, left_field in fields:
        used = getattr(consumable, used_field)
        if used is None:
            continue
        # The library keeps the replacement interval only inside "time left".
        wear.append(Wear(part, used, used + getattr(consumable, left_field), unit))
    return wear


def to_history(summary: Any) -> History:
    record = summary.last_clean_record
    last = None
    if record is not None:
        last = Run(
            started=record.begin_datetime,
            seconds=record.duration,
            area_m2=record.square_meter_area,
            completed=None if record.complete is None else bool(record.complete),
        )
    return History(
        runs=summary.clean_count,
        seconds=summary.clean_time,
        area_m2=summary.square_meter_clean_area,
        last=last,
    )


async def _call[T](action: Callable[[], Awaitable[T]]) -> T:
    try:
        return await action()
    except RoborockInvalidCredentials as err:
        raise NotSignedIn("The Roborock login has expired. Run 'roborock-mcp login'.") from err
    except (RoborockException, TimeoutError, OSError) as err:
        _LOGGER.warning("Roborock request failed: %s", type(err).__name__)
        raise Unavailable("The vacuum did not answer. Is it switched on and online?") from err


class _V1Vacuum:
    def __init__(self, device: RoborockDevice) -> None:
        self._device = device
        properties = device.v1_properties
        assert properties is not None  # checked by the provider
        self._properties = properties

    def info(self) -> DeviceInfo:
        return DeviceInfo(
            name=self._device.name,
            model=self._device.product.model,
            protocol=self._device.device_info.pv or "unknown",
            firmware=self._device.device_info.fv or "unknown",
        )

    async def status(self) -> Status:
        await _call(self._properties.status.refresh)
        return to_status(self._properties.status, self._device.is_local_connected)

    async def wear(self) -> Sequence[Wear]:
        await _call(self._properties.consumables.refresh)
        return to_wear(self._properties.consumables)

    async def history(self) -> History:
        await _call(self._properties.clean_summary.refresh)
        return to_history(self._properties.clean_summary)

    async def rooms(self) -> Sequence[Room]:
        await _call(self._properties.rooms.refresh)
        return [Room(room.segment_id, room.name) for room in self._properties.rooms.rooms or []]

    async def _send(self, command: RoborockCommand, params: Any = None) -> None:
        await _call(lambda: self._properties.command.send(command, params))

    async def start(self) -> None:
        await self._send(RoborockCommand.APP_START)

    async def resume_zones(self) -> None:
        await self._send(RoborockCommand.RESUME_ZONED_CLEAN)

    async def resume_rooms(self) -> None:
        await self._send(RoborockCommand.RESUME_SEGMENT_CLEAN)

    async def pause(self) -> None:
        await self._send(RoborockCommand.APP_PAUSE)

    async def dock(self) -> None:
        await self._send(RoborockCommand.APP_CHARGE)

    async def clean_rooms(self, ids: Sequence[int]) -> None:
        await _call(lambda: self._properties.rooms.clean_segments(list(ids)))


class RoborockProvider:
    """Connects with the stored login, and again when the login is replaced."""

    def __init__(self, store: LoginStore, cache_path: Path, device: str | None) -> None:
        self._store = store
        self._cache_path = cache_path
        self._wanted = device
        self._lock = asyncio.Lock()
        self._manager: DeviceManager | None = None
        self._cache: FileCache | None = None
        self._version: int | None = None

    async def get(self) -> Vacuum:
        async with self._lock:
            manager = await self._connect()
            device = self._pick(await manager.get_devices())
            if device.v1_properties is None:
                model, protocol = device.product.model, device.device_info.pv
                raise Unsupported(f"Model {model} (protocol {protocol}) is not supported yet.")
            if not device.is_connected:
                raise Unavailable("The vacuum is not connected yet.")
            await self._flush()
            return _V1Vacuum(device)

    async def _connect(self) -> DeviceManager:
        version = self._store.version()
        if version is None:
            await self.close()
            raise NotSignedIn("Not signed in to Roborock. Run 'roborock-mcp login'.")
        if self._manager is not None and version == self._version:
            return self._manager
        replaced = self._version is not None and version != self._version
        await self.close()
        if replaced:
            # The cache belongs to the old account.
            self._cache_path.unlink(missing_ok=True)
        login = self._store.load()
        assert login is not None
        self._cache = open_cache(self._cache_path)
        params = UserParams(
            username=login.email,
            user_data=UserData.from_dict(login.user_data),
            base_url=login.base_url,
        )
        cache = self._cache
        self._manager = await _call(
            lambda: create_device_manager(params, cache=cache, prefer_cache=True)
        )
        self._version = version
        await self._flush()
        return self._manager

    def _pick(self, devices: list[RoborockDevice]) -> RoborockDevice:
        if self._wanted:
            devices = [d for d in devices if self._wanted in (d.duid, d.name)]
        if len(devices) == 1:
            return devices[0]
        if not devices:
            raise Unsupported("No supported vacuum in this account (see 'roborock-mcp devices').")
        names = ", ".join(sorted(d.name for d in devices))
        raise Unsupported(f"Several vacuums ({names}): set ROBOROCK_DEVICE to one name.")

    async def _flush(self) -> None:
        if self._cache is not None:
            try:
                await self._cache.flush()
            except Exception as err:  # the cache is optional, the call must not fail on it
                _LOGGER.warning("device cache not written: %s", type(err).__name__)

    async def close(self) -> None:
        manager, self._manager, self._version = self._manager, None, None
        if manager is not None:
            await manager.close()
