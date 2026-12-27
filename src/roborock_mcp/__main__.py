"""Wiring and the command line: serve (default), login, devices."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import uvicorn
from prometheus_client import CollectorRegistry, start_http_server
from roborock.data import UserData
from roborock.exceptions import RoborockException
from roborock.web_api import RoborockApiClient

from . import __version__
from .adapter import RoborockProvider
from .domain import VacuumService
from .login_store import Login, LoginStore
from .mcp_server import build_server
from .metrics import SnapshotCollector
from .poller import Poller


@dataclass(frozen=True)
class Config:
    data_dir: Path
    device: str | None
    mcp_port: int
    metrics_port: int
    poll_seconds: float

    @classmethod
    def from_env(cls, env: dict[str, str]) -> Config:
        config = cls(
            data_dir=Path(env.get("DATA_DIR", "/data")),
            device=env.get("ROBOROCK_DEVICE") or None,
            mcp_port=int(env.get("MCP_PORT", "8000")),
            metrics_port=int(env.get("METRICS_PORT", "9090")),
            poll_seconds=float(env.get("POLL_SECONDS", "30")),
        )
        if config.poll_seconds < 10:
            raise ValueError("POLL_SECONDS must be at least 10")
        return config


class App:
    def __init__(self, config: Config) -> None:
        self._config = config
        self._store = LoginStore(config.data_dir / "login.json")

    async def serve(self) -> None:
        provider = RoborockProvider(
            self._store, self._config.data_dir / "cache.pickle", self._config.device
        )
        service = VacuumService(provider)
        poller = Poller(service, self._config.poll_seconds, lambda: datetime.now(UTC))
        registry = CollectorRegistry()
        registry.register(SnapshotCollector(lambda: poller.snapshot))
        start_http_server(self._config.metrics_port, registry=registry)
        http = build_server(service, __version__).streamable_http_app(
            stateless_http=True, host="0.0.0.0"
        )
        server = uvicorn.Server(
            uvicorn.Config(http, host="0.0.0.0", port=self._config.mcp_port, access_log=False)
        )
        polling = asyncio.create_task(poller.run())
        try:
            await server.serve()
        finally:
            polling.cancel()
            with suppress(asyncio.CancelledError):
                await polling
            await provider.close()

    async def login(self) -> None:
        """Signs in with the code Roborock mails; no password is asked or stored."""
        email = (await asyncio.to_thread(input, "E-mail of the Roborock account: ")).strip()
        client = RoborockApiClient(username=email)
        await client.request_code_v4()
        code = (await asyncio.to_thread(input, "Code from the e-mail: ")).strip()
        user_data = await client.code_login_v4(code)
        login = Login(email=email, base_url=await client.base_url, user_data=user_data.as_dict())
        self._store.save(login)
        print("Signed in.")
        await self.devices()

    async def devices(self) -> None:
        """Lists model and protocol of every device; keys and IDs stay out."""
        login = self._store.load()
        if login is None:
            raise SystemExit("Not signed in. Run 'roborock-mcp login'.")
        client = RoborockApiClient(username=login.email, base_url=login.base_url)
        home = await client.get_home_data_v3(UserData.from_dict(login.user_data))
        for device, product in home.device_products.values():
            supported = "supported" if device.pv == "1.0" else "NOT supported yet"
            print(f"{device.name}: {product.model}, protocol {device.pv} ({supported})")


def main() -> None:
    parser = argparse.ArgumentParser(prog="roborock-mcp")
    parser.add_argument(
        "command", nargs="?", default="serve", choices=("serve", "login", "devices")
    )
    command = parser.parse_args().command
    # The library logs account data at DEBUG and INFO.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    app = App(Config.from_env(dict(os.environ)))
    action = {"serve": app.serve, "login": app.login, "devices": app.devices}[command]
    try:
        asyncio.run(action())
    except RoborockException as err:
        sys.exit(f"Roborock: {err}")
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
