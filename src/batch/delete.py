"""Delete regular files while retaining the directory tree (macOS/POSIX)."""

from __future__ import annotations

import os
import stat
from pathlib import Path
from functools import partial


def _skip_permission(error: OSError, *, errors: list[str]) -> None:
    if not isinstance(error, PermissionError):
        raise error
    errors.append(str(error))


def plan_deletions(root: Path, errors: list[str] | None = None) -> dict[Path, os.stat_result]:
    """Include hidden files, but never follow symbolic links."""
    if not root.is_dir():
        raise NotADirectoryError(f"Not a directory: {root}")
    errors = errors if errors is not None else []
    files: dict[Path, os.stat_result] = {}
    for directory, _, names, fd in os.fwalk(root, onerror=partial(_skip_permission, errors=errors)):
        for name in sorted(names):
            try:
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except PermissionError as exc:
                errors.append(f"{Path(directory) / name}: {exc}")
                continue
            if stat.S_ISREG(info.st_mode):
                files[Path(directory) / name] = info
    return dict(sorted(files.items()))


def apply_deletions(
    root: Path, files: dict[Path, os.stat_result], errors: list[str] | None = None,
) -> int:
    """Unlink only planned, unchanged files through their open directory."""
    errors = errors if errors is not None else []
    remaining = dict(files)
    deleted = 0
    for directory, _, names, fd in os.fwalk(root, onerror=partial(_skip_permission, errors=errors)):
        for name in sorted(names):
            path = Path(directory) / name
            if path not in remaining:
                continue
            before = remaining[path]
            try:
                now = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except PermissionError as exc:
                errors.append(f"{path}: {exc}")
                del remaining[path]
                continue
            fields = ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns")
            if any(getattr(before, field) != getattr(now, field) for field in fields):
                raise OSError(f"File changed since preview: {path}")
            try:
                os.unlink(name, dir_fd=fd)
            except PermissionError as exc:
                errors.append(f"{path}: {exc}")
                del remaining[path]
                continue
            deleted += 1
            del remaining[path]
            print(f"DELETED  {path}", flush=True)
    for path in remaining:
        errors.append(f"Planned file disappeared or became inaccessible: {path}")
    return deleted


def format_size(size: int) -> str:
    amount = float(size)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if amount < 1024 or unit == "TiB":
            return f"{amount:.2f} {unit} ({size:,} bytes)"
        amount /= 1024
    raise AssertionError("unreachable")
