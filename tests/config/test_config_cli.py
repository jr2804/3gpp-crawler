"""Tests for the config provenance and doctor commands."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tdoc_crawler.cli.config_app import config_app
from tdoc_crawler.config.sources import load_config_file

runner = CliRunner()


def test_show_sources_reports_winning_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`config show --sources` names the file that supplied a setting."""
    monkeypatch.chdir(tmp_path)
    _write_project_config(tmp_path, "[http]\ntimeout = 7\n")

    result = runner.invoke(config_app, ["show", "--sources"])

    assert result.exit_code == 0, result.output
    assert "http.timeout" in result.output
    assert "7" in result.output
    assert "3gpp-crawler.toml" in result.output


def test_show_sources_reports_overridden_values(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A local variant wins and the loser is listed as overridden."""
    monkeypatch.chdir(tmp_path)
    _write_project_config(tmp_path, "[http]\ntimeout = 7\n")
    _write_project_config(tmp_path, "[http]\ntimeout = 9\n", name="3gpp-crawler.local.toml")

    result = runner.invoke(config_app, ["show", "--sources"])

    assert result.exit_code == 0, result.output
    assert "9" in result.output
    assert "3gpp-crawler.local.toml" in result.output
    assert "7 @" in result.output or "3gpp-crawler.toml" in result.output


def test_show_without_sources_still_exports_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The plain show output is unchanged."""
    monkeypatch.chdir(tmp_path)
    _write_project_config(tmp_path, "[http]\ntimeout = 7\n")

    result = runner.invoke(config_app, ["show"])

    assert result.exit_code == 0, result.output
    assert "[http]" in result.output
    assert "Configuration sources" not in result.output


def test_doctor_reports_broken_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An unparsable discovered file makes doctor exit 1 and name the file."""
    monkeypatch.chdir(tmp_path)
    _write_project_config(tmp_path, "[http\ntimeout = 7\n")

    result = runner.invoke(config_app, ["doctor"])

    assert result.exit_code == 1, result.output
    assert "Problems:" in result.output
    assert "3gpp-crawler.toml" in result.output


def test_doctor_json_is_machine_readable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`doctor --json` emits locations and problems as JSON."""
    monkeypatch.chdir(tmp_path)
    _write_project_config(tmp_path, "[http\ntimeout = 7\n")

    result = runner.invoke(config_app, ["doctor", "--json"])

    assert result.exit_code == 1, result.output
    payload = json.loads(result.output)
    assert payload["problems"]
    assert payload["locations"]
    assert any(location["path"].endswith("3gpp-crawler.toml") for location in payload["locations"])


def _write_project_config(tmp_path: Path, content: str, name: str = "3gpp-crawler.toml") -> Path:
    """Write a project config file and return its path."""
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def test_validate_accepts_yaml_file(tmp_path: Path) -> None:
    """`config validate --file` parses YAML instead of rejecting it as TOML."""
    path = tmp_path / "config.yaml"
    path.write_text("http:\n  timeout: 5\n", encoding="utf-8")

    result = runner.invoke(config_app, ["validate", "--file", str(path)])

    assert result.exit_code in (0, 3), result.output
    assert "Syntax error" not in result.output


def test_init_yaml_round_trip(tmp_path: Path) -> None:
    """A generated YAML config can be loaded and validated."""
    path = tmp_path / "config.yaml"

    created = runner.invoke(config_app, ["init", str(path), "--format", "yaml"])
    assert created.exit_code == 0, created.output

    document = load_config_file(path)
    assert "path" in document
    assert "http" in document

    validated = runner.invoke(config_app, ["validate", "--file", str(path)])
    assert validated.exit_code in (0, 3), validated.output
    assert "Syntax error" not in validated.output


def test_doctor_exits_zero_without_config_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A clean hierarchy makes doctor succeed."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))

    result = runner.invoke(config_app, ["doctor"])

    assert result.exit_code == 0, result.output
    assert "All discovered config files parsed" in result.output


def test_doctor_lists_searched_locations(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Doctor prints the hierarchy locations it searched."""
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(config_app, ["doctor"])

    assert "Searched locations" in result.output
    assert "3gpp-crawler" in result.output
