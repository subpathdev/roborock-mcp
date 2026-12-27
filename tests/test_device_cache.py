"""The library's own traits fill the cache, as they do against a real vacuum."""

import asyncio

from roborock.data import HomeDataProduct, RoborockCategory
from roborock.devices.cache import DeviceCache
from roborock.devices.traits.v1.device_features import DeviceFeaturesTrait
from roborock.devices.traits.v1.network_info import NetworkInfoTrait

from roborock_mcp.adapter import RoborockProvider
from roborock_mcp.device_cache import open_cache
from roborock_mcp.login_store import Login, LoginStore


class _Channel:
    """Like the library's RPC channel, it holds a local function and can't be pickled."""

    def __init__(self, response):
        async def send_command(command, **kwargs):
            return response

        self.send_command = send_command


async def _fill(cache):
    device_cache = DeviceCache("duid", cache)
    product = HomeDataProduct(
        id="p", name="n", model="roborock.vacuum.a1", category=RoborockCategory.VACUUM
    )
    features = DeviceFeaturesTrait(product, device_cache)
    local_info = {
        "name": "x",
        "bom": "x",
        "location": "de",
        "language": "en",
        "wifiplan": "x",
        "timezone": "Europe/Berlin",
        "featureset": 1,
    }
    answer = {"local_info": local_info, "feature_info": [], "new_feature_info": 1}
    features._rpc_channel = _Channel([answer])
    await features.refresh()
    network = NetworkInfoTrait("duid", device_cache)
    network._rpc_channel = _Channel({"ip": "192.0.2.7"})
    await network.refresh()


def test_flush_and_reload(tmp_path):
    async def run():
        cache = open_cache(tmp_path / "cache")
        await _fill(cache)
        await cache.flush()
        return (await open_cache(tmp_path / "cache").get()).device_info["duid"]

    device = asyncio.run(run())
    assert device.network_info is not None and device.network_info.ip == "192.0.2.7"
    assert device.device_features is not None


def test_unreadable_file_counts_as_empty(tmp_path):
    for content in (b"", b"not a pickle"):
        (tmp_path / "cache").write_bytes(content)
        assert asyncio.run(open_cache(tmp_path / "cache").get()).device_info == {}


class _Device:
    v1_properties = object()
    is_connected = True


class _Manager:
    async def get_devices(self):
        return [_Device()]


class _BrokenCache:
    async def flush(self):
        raise AttributeError("Can't get local object")


def test_failed_flush_does_not_fail_the_call(tmp_path):
    store = LoginStore(tmp_path / "login.json")
    store.save(Login("a@example.org", "https://euiot.roborock.com", {"a": 1}))
    provider = RoborockProvider(store, tmp_path / "cache", None)
    # An already connected provider
    provider._manager, provider._version = _Manager(), store.version()
    provider._cache = _BrokenCache()
    assert asyncio.run(provider.get()) is not None
