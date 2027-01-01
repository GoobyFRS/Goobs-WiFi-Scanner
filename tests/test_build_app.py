"""Tests for build metadata helpers."""

import tomllib
from pathlib import Path

import pytest

import build_app
from app.version import get_app_version, read_project_version


def test_app_version_comes_from_pyproject():
    """The runtime version must be the pyproject.toml version."""
    pyproject_path = Path(__file__).resolve().parents[1] / "pyproject.toml"
    project_version = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))["project"]["version"]

    assert get_app_version() == project_version
    assert build_app.extract_version_from_pyproject() == project_version


def test_read_project_version_rejects_missing_version(tmp_path):
    """A pyproject.toml without a version should fail fast."""
    pyproject_path = tmp_path / "pyproject.toml"
    pyproject_path.write_text("[project]\nname = 'demo'\n", encoding="utf-8")

    with pytest.raises(ValueError):
        read_project_version(pyproject_path)


@pytest.mark.parametrize(
    ("value", "expected"),
    [("v0.5.4", "0.5.4"), ("0.5.4", "0.5.4"), ("  v0.5.4  ", "0.5.4")],
)
def test_normalize_version_strips_v_prefix(value, expected):
    """Version normalization should remove a leading v and trim whitespace."""
    assert build_app.normalize_version(value) == expected


def test_normalize_version_rejects_invalid_input():
    """Invalid version values should fail fast instead of producing bad names."""
    with pytest.raises((TypeError, ValueError)):
        build_app.normalize_version("")
    with pytest.raises(TypeError):
        build_app.normalize_version(None)


def test_copy_stable_executable_creates_desktop_target(tmp_path):
    """The build should retain a stable executable name for shortcuts."""
    dist_directory = tmp_path / "dist"
    dist_directory.mkdir()
    versioned_path = dist_directory / "Goobs-WiFi-Scanner-0.5.4.exe"
    versioned_path.write_bytes(b"test executable")

    stable_path = build_app.copy_stable_executable(
        dist_directory,
        "Goobs-WiFi-Scanner-0.5.4.exe",
    )

    assert stable_path == dist_directory / "Goobs-WiFi-Scanner.exe"


def test_find_missing_modules_reports_only_missing_names():
    """Only modules that are not installed should be reported."""
    module_names = ("json", "module_that_does_not_exist")

    assert build_app.find_missing_modules(module_names) == [
        "module_that_does_not_exist"
    ]


def test_build_stops_when_required_module_is_missing(monkeypatch):
    """The build must fail before PyInstaller runs without a runtime module."""
    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("PyInstaller should not run")

    monkeypatch.setattr(build_app, "find_missing_modules", lambda: ["PySide6"])
    monkeypatch.setattr(build_app.subprocess, "run", fail_if_called)

    assert build_app.main() == 1


def test_runtime_dependencies_are_in_requirements():
    """CI installs requirements.txt, so it must cover runtime dependencies."""
    project_root = Path(__file__).resolve().parents[1]
    project = tomllib.loads(
        (project_root / "pyproject.toml").read_text(encoding="utf-8")
    )["project"]
    requirement_lines = (project_root / "requirements.txt").read_text(
        encoding="utf-8"
    ).splitlines()
    installed_names = {line.split("==")[0].lower() for line in requirement_lines}

    assert {name.lower() for name in project["dependencies"]} <= installed_names
