"""Build the packaged app using the version from pyproject.toml."""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
from pathlib import Path

from app.version import read_project_version

PROJECT_ROOT = Path(__file__).resolve().parent
PYPROJECT_PATH = PROJECT_ROOT / "pyproject.toml"
REQUIRED_MODULES = ("PySide6", "speedtest")


def extract_version_from_pyproject(path: Path = PYPROJECT_PATH) -> str:
    """Read the project version from pyproject.toml, the single source of truth.

    Args:
        path: Path to the pyproject.toml file.

    Returns:
        The raw version string from the ``[project]`` table.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file has no usable ``[project].version`` value.
    """
    return read_project_version(path)


def normalize_version(version: str) -> str:
    """Remove a leading 'v' for PyInstaller naming compatibility.
    Args:
        version: Version string to normalize.
    Returns:
        The normalized version string.
    Raises:
        TypeError: If the input is not a string.
        ValueError: If the input is blank after trimming.
    """
    if not isinstance(version, str):
        raise TypeError("version must be a string.")

    normalized = version.strip()
    if not normalized:
        raise ValueError("version cannot be empty.")

    return normalized.lstrip("vV")


def find_missing_modules(
    module_names: tuple[str, ...] = REQUIRED_MODULES,
) -> list[str]:
    """Find runtime modules that are not installed.

    PyInstaller only warns about missing imports, so a build without them
    succeeds but produces an executable that cannot start.

    Args:
        module_names: Top-level module names the packaged app needs.

    Returns:
        The names that cannot be imported, in the given order.
    """
    return [
        module_name
        for module_name in module_names
        if importlib.util.find_spec(module_name) is None
    ]


def copy_stable_executable(
    dist_directory: Path,
    versioned_name: str,
) -> Path:
    """Copy a versioned build to the stable desktop/shortcut executable name.

    Args:
        dist_directory: Directory containing the versioned executable.
        versioned_name: Executable name with extension, including the version.

    Returns:
        Path to the stable executable copy.

    Raises:
        FileNotFoundError: If the versioned executable was not produced.
    """
    versioned_path = dist_directory / versioned_name
    if not versioned_path.is_file():
        raise FileNotFoundError(
            f"Versioned executable not found: {versioned_path}"
        )

    stable_path = dist_directory / "Goobs-WiFi-Scanner.exe"
    shutil.copy2(versioned_path, stable_path)
    return stable_path


def main() -> int:
    """Build the packaged Windows executable using the pyproject.toml version."""
    missing_modules = find_missing_modules()
    if missing_modules:
        print(f"Missing required modules: {', '.join(missing_modules)}")
        return 1

    version = normalize_version(extract_version_from_pyproject())
    executable_name = f"Goobs-WiFi-Scanner-{version}"
    command = [
        "pyinstaller",
        "--onefile",
        "--noconsole",
        "--icon",
        "assets\\icon.ico",
        "--add-data",
        f"pyproject.toml{os.pathsep}.",
        "--name",
        executable_name,
        "main.py",
    ]

    print(f"Building {executable_name} from pyproject.toml version={version}")
    result = subprocess.run(command, cwd=str(PROJECT_ROOT), check=False)
    if result.returncode != 0:
        return result.returncode

    try:
        stable_path = copy_stable_executable(
            PROJECT_ROOT / "dist",
            f"{executable_name}.exe",
        )
    except FileNotFoundError as error:
        print(error)
        return 1

    print(f"Stable shortcut target: {stable_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
