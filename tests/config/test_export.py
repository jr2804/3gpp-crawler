"""Tests for config export functionality."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from tdoc_crawler.config.export import ConfigExporter
from tdoc_crawler.config.settings import ThreeGPPConfig


class TestConfigExporter:
    """Test ConfigExporter class."""

    def test_initialization_uses_defaults(self) -> None:
        """Initialization without an argument builds a config with defaults."""
        exporter = ConfigExporter()
        assert isinstance(exporter.config, ThreeGPPConfig)

    def test_initialization_keeps_given_config(self) -> None:
        """A provided config instance is kept as-is."""
        config = ThreeGPPConfig()
        exporter = ConfigExporter(config)
        assert exporter.config is config

    def test_export_toml_includes_comments(self) -> None:
        """TOML export includes field descriptions as comments."""
        exporter = ConfigExporter()
        toml = exporter.export()

        assert "#" in toml  # Has comments
        assert "cache_dir" in toml
        assert "cache_ttl" in toml  # Check for actual field in the model

    def test_toml_has_section_headers(self) -> None:
        """TOML export includes section headers."""
        exporter = ConfigExporter()
        toml = exporter.export()

        assert "[path]" in toml
        assert "[http]" in toml
        assert "[credentials]" in toml

    def test_export_is_toml_only(self) -> None:
        """Export takes no format argument: TOML is the only config format."""
        parameters = inspect.signature(ConfigExporter.export).parameters

        assert list(parameters) == ["self"]

    def test_save_creates_file(self, tmp_path: Path) -> None:
        """Save creates output file."""
        exporter = ConfigExporter()
        output = tmp_path / "config.toml"

        exporter.save(output)

        assert output.exists()
        assert "cache_dir" in output.read_text()

    def test_save_raises_on_existing_file(self, tmp_path: Path) -> None:
        """Save raises error if file exists and force=False."""
        output = tmp_path / "config.toml"
        output.write_text("existing")

        exporter = ConfigExporter()

        with pytest.raises(FileExistsError):
            exporter.save(output)

    def test_save_overwrites_with_force(self, tmp_path: Path) -> None:
        """Save overwrites existing file with force=True."""
        output = tmp_path / "config.toml"
        output.write_text("existing")

        exporter = ConfigExporter()
        exporter.save(output, force=True)

        assert "cache_dir" in output.read_text()

    @pytest.mark.parametrize("suffix", [".yaml", ".yml", ".json", ".ini", ""])
    def test_save_rejects_non_toml_paths(self, tmp_path: Path, suffix: str) -> None:
        """Non-TOML output paths are rejected before anything is written."""
        output = tmp_path / f"config{suffix}"

        with pytest.raises(ValueError, match="only TOML is supported"):
            ConfigExporter().save(output)

        assert not output.exists()
