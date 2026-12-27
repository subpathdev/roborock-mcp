"""The Roborock login on disk. It holds account tokens: mode 0600, never logged."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_VERSION = 1


@dataclass(frozen=True)
class Login:
    email: str = field(repr=False)
    base_url: str
    user_data: dict[str, Any] = field(repr=False)  # the library's own format

    def __post_init__(self) -> None:
        if not self.email or not self.base_url.startswith("https://") or not self.user_data:
            raise ValueError("incomplete Roborock login")


class LoginStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def version(self) -> int | None:
        """Changes whenever the login is replaced; None without a login."""
        try:
            return self._path.stat().st_mtime_ns
        except FileNotFoundError:
            return None

    def load(self) -> Login | None:
        try:
            raw = json.loads(self._path.read_text())
        except FileNotFoundError:
            return None
        if raw.get("version") != _VERSION:
            raise ValueError("unknown login file version")
        return Login(email=raw["email"], base_url=raw["base_url"], user_data=raw["user_data"])

    def save(self, login: Login) -> None:
        document = {
            "version": _VERSION,
            "email": login.email,
            "base_url": login.base_url,
            "user_data": login.user_data,
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # mkstemp creates the file with mode 0600.
        fd, tmp = tempfile.mkstemp(dir=self._path.parent, prefix=".login-")
        try:
            with os.fdopen(fd, "w") as file:
                json.dump(document, file)
            os.replace(tmp, self._path)
        finally:
            Path(tmp).unlink(missing_ok=True)
