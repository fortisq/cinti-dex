"""One Windows-drive to WSL-mount path converter.

Every adapter and verifier that shells into WSL must map ``G:\\proj`` to
``/mnt/g/proj`` the same way, including drive-less (already-POSIX) paths.
"""

from __future__ import annotations

from pathlib import Path


def wsl_path(path: Path | str) -> str:
    value = Path(path)
    drive = value.drive.rstrip(":").lower()
    rest = value.as_posix()[2:] if value.drive else value.as_posix()
    return f"/mnt/{drive}{rest}" if drive else rest