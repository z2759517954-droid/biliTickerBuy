"""Application version helpers."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import sys

import tomllib

from packaging.version import Version

UNKNOWN_VERSION = "未知"


def get_app_version() -> str:
    """Prefer this checkout; never use an unrelated install for a frozen app."""
    bundle = getattr(sys, "_MEIPASS", None)
    root = Path(bundle or Path(__file__).resolve().parent)
    try:
        with (root / "pyproject.toml").open("rb") as fh:
            project = tomllib.load(fh)["project"]
        if project["name"] == "bilitickerbuy" and isinstance(project["version"], str):
            return str(Version(project["version"]))
    except (OSError, ValueError, TypeError, KeyError):
        pass

    if bundle or getattr(sys, "frozen", False):
        return UNKNOWN_VERSION
    try:
        return str(Version(version("bilitickerbuy")))
    except (PackageNotFoundError, ValueError, TypeError):
        return UNKNOWN_VERSION
