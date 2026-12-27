"""Keeps the last known readings, so a Prometheus scrape never talks to the device."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from .domain import DeviceInfo, History, NotSignedIn, Status, VacuumError, VacuumService, Wear

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Snapshot:
    signed_in: bool = False
    up: bool = False
    last_success: datetime | None = None
    errors: int = 0
    info: DeviceInfo | None = None
    status: Status | None = None
    wear: Sequence[Wear] = ()
    history: History | None = None


class Poller:
    # Status changes by the second, wear and totals only after a run.
    SLOW_EVERY = 10
    # Every cloud request counts against Roborock's limits.
    CLOUD_SLOWDOWN = 4

    def __init__(
        self, service: VacuumService, interval: float, clock: Callable[[], datetime]
    ) -> None:
        self._service = service
        self._interval = interval
        self._clock = clock
        self._polls = 0
        self.snapshot = Snapshot()

    async def poll(self) -> None:
        try:
            status = await self._service.status()
            info = await self._service.info()
            self.snapshot = replace(
                self.snapshot,
                signed_in=True,
                up=True,
                last_success=self._clock(),
                info=info,
                status=status,
            )
            if self._polls % self.SLOW_EVERY == 0 or self.snapshot.history is None:
                self.snapshot = replace(
                    self.snapshot,
                    wear=await self._service.wear(),
                    history=await self._service.history(),
                )
            self._polls += 1
        except NotSignedIn:
            self.snapshot = Snapshot(errors=self.snapshot.errors)
        except VacuumError as err:
            _LOGGER.warning("poll failed: %s", err)
            # Stale state must not look current.
            self.snapshot = replace(
                self.snapshot,
                signed_in=True,
                up=False,
                status=None,
                errors=self.snapshot.errors + 1,
            )

    def delay(self) -> float:
        status = self.snapshot.status
        if status is not None and status.local:
            return self._interval
        return self._interval * self.CLOUD_SLOWDOWN

    async def run(self) -> None:
        while True:
            try:
                await self.poll()
            except Exception:
                _LOGGER.exception("poll crashed")
            await asyncio.sleep(self.delay())
