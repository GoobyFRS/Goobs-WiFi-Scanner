"""Application version lookup.

``pyproject.toml`` is the single source of truth for the version. Packaged
builds bundle that file (see ``build_app.py``) so the same lookup works at
runtime inside the PyInstaller executable.
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

PYPROJECT_NAME = "pyproject.toml"
UNKNOWN_VERSION = "unknown"


def get_pyproject_path() -> Path:
    """Locate pyproject.toml for source checkouts and PyInstaller bundles.

    Returns:
        Path to the expected pyproject.toml file (it may not exist).
    """
    bundle_directory = getattr(sys, "_MEIPASS", None)
    if bundle_directory is not None:
        return Path(bundle_directory) / PYPROJECT_NAME
    return Path(__file__).resolve().parents[1] / PYPROJECT_NAME


def read_project_version(pyproject_path: Path) -> str:
    """Read ``[project].version`` from a pyproject.toml file.

    Args:
        pyproject_path: Path to the pyproject.toml file.

    Returns:
        The version string.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file has no usable ``[project].version`` value.
    """
    if not pyproject_path.is_file():
        raise FileNotFoundError(f"Project file not found: {pyproject_path}")

    with pyproject_path.open("rb") as handle:
        project_table = tomllib.load(handle).get("project", {})
    version = project_table.get("version")
    if not isinstance(version, str) or not version.strip():
        raise ValueError(f"No [project].version in {pyproject_path}")
    return version.strip()


def get_app_version() -> str:
    """Return the application version, or ``"unknown"`` if it cannot be read.

    Returns:
        The version from pyproject.toml, or ``UNKNOWN_VERSION`` on failure.
    """
    try:
        return read_project_version(get_pyproject_path())
    except (OSError, ValueError):
        return UNKNOWN_VERSION
