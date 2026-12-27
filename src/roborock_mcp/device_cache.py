"""python-roborock's on-disk device cache, made safe to write and to read.

The library (7.41.0) puts its live "trait" objects into the cache it pickles: the network info
and the device features. Those hold the connection to the vacuum, which contains a local
function, so pickling raises. Here they are written as the plain data classes they extend.

The cache only saves requests; without it everything is fetched again. So a file that can't be
read counts as empty. The library opens the file before it pickles, so a failed write leaves
it empty.
"""

from __future__ import annotations

import logging
import pickle
from dataclasses import fields, replace
from pathlib import Path
from typing import Any

from roborock.data import NetworkInfo
from roborock.device_features import DeviceFeatures
from roborock.devices.cache import CacheData
from roborock.devices.file_cache import FileCache

_LOGGER = logging.getLogger(__name__)


def _plain[T](kind: type[T], value: T | None) -> T | None:
    if value is None:
        return None
    return kind(**{field.name: getattr(value, field.name) for field in fields(kind)})  # type: ignore[arg-type]


def _serialize(data: CacheData) -> bytes:
    devices = {
        duid: replace(
            device,
            network_info=_plain(NetworkInfo, device.network_info),
            device_features=_plain(DeviceFeatures, device.device_features),
        )
        for duid, device in data.device_info.items()
    }
    return pickle.dumps(replace(data, device_info=devices))


def _deserialize(raw: bytes) -> Any:
    try:
        return pickle.loads(raw)
    except Exception as err:  # a damaged pickle can raise almost anything
        _LOGGER.warning("ignoring the unreadable device cache: %s", type(err).__name__)
        return None


def open_cache(path: Path) -> FileCache:
    return FileCache(path, serialize_fn=_serialize, deserialize_fn=_deserialize)
