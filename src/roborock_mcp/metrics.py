"""Prometheus metrics, built from the poller's last snapshot on every scrape."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily, Metric
from prometheus_client.registry import Collector

from .domain import State, WearUnit
from .poller import Snapshot


def _gauge(name: str, help_: str, value: float) -> GaugeMetricFamily:
    return GaugeMetricFamily(name, help_, value=value)


class SnapshotCollector(Collector):
    def __init__(self, snapshot: Callable[[], Snapshot]) -> None:
        self._snapshot = snapshot

    def collect(self) -> Iterable[Metric]:
        snapshot = self._snapshot()
        yield _gauge("roborock_signed_in", "A Roborock login is stored", snapshot.signed_in)
        yield _gauge("roborock_up", "The last poll of the vacuum succeeded", snapshot.up)
        yield CounterMetricFamily("roborock_poll_errors", "Failed polls", value=snapshot.errors)
        if snapshot.last_success is not None:
            yield _gauge(
                "roborock_last_success_timestamp_seconds",
                "Time of the last successful poll",
                snapshot.last_success.timestamp(),
            )
        if snapshot.info is not None:
            info = GaugeMetricFamily(
                "roborock_info", "The vacuum", labels=["name", "model", "protocol", "firmware"]
            )
            device = snapshot.info
            info.add_metric([device.name, device.model, device.protocol, device.firmware], 1)
            yield info
        yield from self._status(snapshot)
        yield from self._wear(snapshot)
        yield from self._history(snapshot)

    def _status(self, snapshot: Snapshot) -> Iterable[Metric]:
        status = snapshot.status
        if status is None:
            return
        state = GaugeMetricFamily("roborock_state", "1 for the current state", labels=["state"])
        for candidate in State:
            state.add_metric([candidate.value], candidate is status.state)
        yield state
        yield _gauge("roborock_local_connection", "Reached over the LAN", status.local)
        if status.battery_percent is not None:
            yield _gauge("roborock_battery_ratio", "Battery charge", status.battery_percent / 100)
        if status.clean_seconds is not None:
            yield _gauge(
                "roborock_cleaning_time_seconds",
                "Duration of the current or last run",
                status.clean_seconds,
            )
        if status.clean_area_m2 is not None:
            yield _gauge(
                "roborock_cleaning_area_square_meters",
                "Area of the current or last run",
                status.clean_area_m2,
            )
        yield _gauge("roborock_error_code", "Robot error code, 0 is fine", status.error_code)
        errors = GaugeMetricFamily("roborock_error", "Active errors", labels=["source", "error"])
        if status.error:
            errors.add_metric(["robot", status.error], 1)
        if status.dock_error and status.dock_error != "ok":
            errors.add_metric(["dock", status.dock_error], 1)
        yield errors

    def _wear(self, snapshot: Snapshot) -> Iterable[Metric]:
        remaining = GaugeMetricFamily(
            "roborock_consumable_remaining_ratio", "Life left of a consumable", labels=["part"]
        )
        used_seconds = GaugeMetricFamily(
            "roborock_consumable_used_seconds", "Run time since replaced", labels=["part"]
        )
        used_count = GaugeMetricFamily(
            "roborock_consumable_used_count", "Uses since replaced", labels=["part"]
        )
        for wear in snapshot.wear:
            remaining.add_metric([wear.part.value], wear.remaining_ratio)
            family = used_seconds if wear.unit is WearUnit.SECONDS else used_count
            family.add_metric([wear.part.value], wear.used)
        yield from (remaining, used_seconds, used_count)

    def _history(self, snapshot: Snapshot) -> Iterable[Metric]:
        history = snapshot.history
        if history is None:
            return
        totals = (
            ("roborock_runs", "Runs ever", history.runs),
            ("roborock_run_seconds", "Cleaning time ever", history.seconds),
            ("roborock_cleaned_area_square_meters", "Area ever cleaned", history.area_m2),
        )
        for name, help_, value in totals:
            if value is not None:
                yield CounterMetricFamily(name, help_, value=value)
        last = history.last
        if last is not None and last.started is not None:
            yield _gauge(
                "roborock_last_run_start_timestamp_seconds",
                "Start of the last run",
                last.started.timestamp(),
            )
