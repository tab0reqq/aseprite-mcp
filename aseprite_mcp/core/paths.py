"""Keep every file the tools touch inside the folders the user allowed.

ASEPRITE_ALLOWED_DIRS lists those folders, separated by os.pathsep (":" on
macOS and Linux, ";" on Windows). Unset or empty, only DEFAULT_ALLOWED_DIR is
allowed. Paths are compared after os.path.realpath, so "..", "~"-free absolute
paths and symlinks that lead outside an allowed folder are all refused.

The setting is read on every call, so a changed .env or test environment
takes effect without restarting anything.
"""
from __future__ import annotations

import functools
import inspect
import os

DEFAULT_ALLOWED_DIR = "~/aseprite-work"

# Tool parameters that name a file or folder on disk. Any parameter whose name
# ends in one of these suffixes is checked too, so new tools are covered.
PATH_PARAM_SUFFIXES = ("filename", "_path", "directory")


def allowed_dirs() -> list[str]:
    """The allowed folders, expanded and resolved, in the order given."""
    raw = os.getenv("ASEPRITE_ALLOWED_DIRS", "").strip()
    entries = [e.strip() for e in raw.split(os.pathsep) if e.strip()] or [DEFAULT_ALLOWED_DIR]
    return [os.path.realpath(os.path.expanduser(e)) for e in entries]


def _within(path: str, root: str) -> bool:
    try:
        return os.path.commonpath([path, root]) == root
    except ValueError:  # different drives on Windows
        return False


def check_path(path: str, extra_roots: tuple[str, ...] = ()) -> str | None:
    """Return an error message when `path` is outside the allowed folders, else None."""
    resolved = os.path.realpath(path)
    roots = allowed_dirs() + [os.path.realpath(r) for r in extra_roots]
    if any(_within(resolved, root) for root in roots):
        return None
    return (
        f"Access denied: '{path}' is outside the allowed folders "
        f"({', '.join(allowed_dirs())}). Set ASEPRITE_ALLOWED_DIRS to change them."
    )


def is_path_param(name: str) -> bool:
    return name.endswith(PATH_PARAM_SUFFIXES)


def guard_paths(fn):
    """Wrap an async tool so it refuses path arguments outside the allowed folders.

    The check runs before the tool body, so a refused call never starts
    Aseprite or touches the disk. Empty strings (optional paths left out) pass.
    """
    signature = inspect.signature(fn)
    path_params = [name for name in signature.parameters if is_path_param(name)]
    if not path_params:
        return fn

    @functools.wraps(fn)
    async def wrapper(*args, **kwargs):
        bound = signature.bind_partial(*args, **kwargs)
        for name in path_params:
            value = bound.arguments.get(name)
            if isinstance(value, str) and value:
                err = check_path(value)
                if err:
                    return err
        return await fn(*args, **kwargs)

    return wrapper
