"""Write a file so that a crash of the computer cannot empty it.

Windows keeps what a program writes in memory for a while. When the power goes in that moment, the
file has its new name and length but holds only zeros. `text` waits until the disk really has it;
`whole` tells a good file from such an empty shell.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path


def text(path: Path, value: str) -> None:
    """Write `value` and wait until it is on the disk. Rename the file only after that."""
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())


def copy(source: Path, target: Path) -> None:
    """Copy beside the target, wait for the disk, then swap the copy in."""
    beside = target.with_name(target.name + ".new")
    shutil.copyfile(source, beside)
    with open(beside, "rb+") as handle:
        os.fsync(handle.fileno())
    os.replace(beside, target)


def whole(path: Path) -> bool:
    """Is there a file with something in it, and not only the zeros a crash leaves behind?"""
    try:
        with open(path, "rb") as handle:
            start = handle.read(4096)
            handle.seek(max(0, path.stat().st_size - 4096))
            return bool(start.strip(b"\0")) and bool(handle.read().strip(b"\0"))
    except OSError:
        return False
