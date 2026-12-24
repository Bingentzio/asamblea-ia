"""Only one server per data folder.

Two servers on the same database would each think they run every review: a
second one would mark the first one's reviews as cut off and could run them twice.
The lock is released by the operating system when the process ends, even if it crashes.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import IO

LOCK_NAME = "asamblea.lock"


class DataFolderInUse(RuntimeError):
    """Another server is already using this data folder."""


def lock_data_folder(data_dir: Path) -> IO:
    """Take the folder's lock. Keep the returned file open while the server runs."""
    data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)  # new folders: owner only
    handle = open(data_dir / LOCK_NAME, "a+")  # noqa: SIM115 - held open on purpose.
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise DataFolderInUse(str(data_dir)) from None
    return handle
