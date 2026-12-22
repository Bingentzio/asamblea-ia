"""Runtime settings. Everything has a safe default: local data folder and loopback only."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from platformdirs import user_data_dir

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def default_data_dir() -> Path:
    env = os.environ.get("ASAMBLEA_DATA_DIR")
    if env:
        return Path(env).expanduser()
    return Path(user_data_dir("asamblea", appauthor=False))


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(default_factory=default_data_dir)
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    # Seconds the demo connection waits before each answer, so the live debate
    # can be followed on screen. Real connections are never slowed down.
    demo_delay: float = 0.0

    @property
    def db_path(self) -> Path:
        return self.data_dir / "asamblea.db"

    @property
    def is_loopback(self) -> bool:
        return self.host in LOOPBACK_HOSTS
