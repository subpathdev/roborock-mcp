"""The mapping from the library's own types, built the way the device's answers are parsed."""

import asyncio
import stat

import pytest
from roborock.data import UserData
from roborock.data.v1.v1_code_mappings import RoborockStateCode
from roborock.data.v1.v1_containers import CleanRecord, CleanSummaryWithDetail, Consumable

from roborock_mcp.adapter import RoborockProvider, to_history, to_state, to_status, to_wear
from roborock_mcp.domain import NotSignedIn, Part, State, Unfinished
from roborock_mcp.login_store import Login, LoginStore


class _Status:
    """The attributes of the library's StatusTrait that the adapter reads."""

    def __init__(self, **values):
        from roborock.data.v1.v1_containers import StatusV2

        parsed = StatusV2.from_dict(values)
        for name in (
            "state",
            "battery",
            "clean_time",
            "error_code",
            "dock_error_status",
            "in_cleaning",
            "square_meter_clean_area",
        ):
            setattr(self, name, getattr(parsed, name))
        self.fan_speed_name = "balanced"


def test_every_library_state_is_mapped():
    unmapped = [c.name for c in RoborockStateCode if to_state(c) is State.UNKNOWN]
    # Novelties that fit no category.
    assert set(unmapped) <= {
        "unknown",
        "in_call",
        "egg_attack",
        "locked",
        "dancing_mode",
        "sorting_items",
        "remote_control_to_pick_up",
        "retracting_the_arm",
    }


def test_status():
    status = to_status(
        _Status(
            state=10, battery=55, clean_time=600, clean_area=12_340_000, error_code=0, in_cleaning=3
        ),
        local=True,
    )
    assert (status.state, status.unfinished) == (State.PAUSED, Unfinished.ROOMS)
    assert (status.battery_percent, status.clean_area_m2, status.error) == (55, 12.3, None)


def test_status_error_and_running_flag():
    status = to_status(_Status(state=5, error_code=1, in_cleaning=1), local=False)
    assert (status.error, status.error_code) == ("lidar_blocked", 1)
    assert status.unfinished is Unfinished.NOTHING


def test_wear_skips_unreported_parts():
    wear = to_wear(
        Consumable.from_dict({"main_brush_work_time": 108000, "strainer_work_times": 15})
    )
    assert [(w.part, w.used, w.limit) for w in wear] == [
        (Part.MAIN_BRUSH, 108000, 1080000),
        (Part.STRAINER, 15, 150),
    ]


def test_history():
    summary = CleanSummaryWithDetail(clean_time=3600, clean_area=50_000_000, clean_count=2)
    summary.last_clean_record = CleanRecord(begin=1_700_000_000, duration=900, complete=1)
    history = to_history(summary)
    assert (history.runs, history.area_m2) == (2, 50.0)
    assert history.last is not None and history.last.completed and history.last.seconds == 900


def _user_data() -> dict:
    region = {"r": "EU", "a": "https://a", "m": "ssl://m:8883", "l": "l"}
    return {"rriot": {"u": "u", "s": "s", "h": "h", "k": "k", "r": region}}


def test_login_store_round_trip_is_private(tmp_path):
    store = LoginStore(tmp_path / "login.json")
    assert store.load() is None and store.version() is None
    data = UserData.from_dict(_user_data()).as_dict()
    store.save(Login("a@example.org", "https://euiot.roborock.com", data))
    loaded = store.load()
    assert loaded is not None
    assert UserData.from_dict(loaded.user_data) == UserData.from_dict(_user_data())
    assert stat.S_IMODE((tmp_path / "login.json").stat().st_mode) == 0o600
    assert "a@example.org" not in repr(loaded)
    assert list(tmp_path.iterdir()) == [tmp_path / "login.json"]


def test_login_rejects_incomplete():
    with pytest.raises(ValueError):
        Login("", "https://x", {"a": 1})


def test_provider_without_login(tmp_path):
    provider = RoborockProvider(LoginStore(tmp_path / "login.json"), tmp_path / "cache", None)
    with pytest.raises(NotSignedIn):
        asyncio.run(provider.get())
