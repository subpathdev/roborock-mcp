import asyncio

import pytest
from fakes import FakeProvider, FakeVacuum, status

from roborock_mcp.domain import (
    InvalidRequest,
    Part,
    State,
    Unfinished,
    Unsupported,
    VacuumService,
    Wear,
    WearUnit,
)


def run(vacuum: FakeVacuum, action: str, *args):
    return asyncio.run(getattr(VacuumService(FakeProvider(vacuum)), action)(*args))


@pytest.mark.parametrize(
    ("action", "state", "unfinished", "commands"),
    [
        ("start", State.CHARGED, Unfinished.NOTHING, ["start"]),
        ("start", State.CLEANING, Unfinished.NOTHING, []),
        ("start", State.PAUSED, Unfinished.EVERYTHING, ["start"]),
        ("start", State.PAUSED, Unfinished.ROOMS, ["resume_rooms"]),
        ("start", State.PAUSED, Unfinished.ZONES, ["resume_zones"]),
        ("pause", State.CLEANING, Unfinished.NOTHING, ["pause"]),
        ("pause", State.RETURNING, Unfinished.NOTHING, ["pause"]),
        ("pause", State.CHARGING, Unfinished.NOTHING, []),
        ("return_to_dock", State.CLEANING, Unfinished.NOTHING, ["dock"]),
        ("return_to_dock", State.PAUSED, Unfinished.ROOMS, ["dock"]),
        ("return_to_dock", State.CHARGED, Unfinished.NOTHING, []),
        ("return_to_dock", State.RETURNING, Unfinished.NOTHING, []),
    ],
)
def test_commands(action, state, unfinished, commands):
    vacuum = FakeVacuum(status(state=state, unfinished=unfinished))
    assert run(vacuum, action)
    assert vacuum.commands == commands


def test_clean_rooms_matches_names_once():
    vacuum = FakeVacuum()
    answer = run(vacuum, "clean_rooms", ["kitchen ", "KITCHEN", "Office"])
    assert vacuum.commands == [("clean_rooms", [16, 17])]
    assert answer == "Started cleaning: Kitchen, Office."


@pytest.mark.parametrize("names", [[], ["Attic"], ["Kitchen", "Attic"]])
def test_clean_rooms_rejects_without_moving(names):
    vacuum = FakeVacuum()
    with pytest.raises(InvalidRequest):
        run(vacuum, "clean_rooms", names)
    assert vacuum.commands == []


def test_clean_rooms_without_rooms():
    vacuum = FakeVacuum(rooms=[])
    with pytest.raises(Unsupported):
        run(vacuum, "clean_rooms", ["Kitchen"])


@pytest.mark.parametrize(("used", "ratio"), [(0, 1.0), (50, 0.5), (150, 0.0)])
def test_wear_ratio(used, ratio):
    assert Wear(Part.FILTER, used, 100, WearUnit.SECONDS).remaining_ratio == ratio


def test_wear_rejects_nonsense():
    with pytest.raises(ValueError):
        Wear(Part.FILTER, 1, 0, WearUnit.USES)
