"""Tests for the config-hierarchy adapter."""

from __future__ import annotations

from pathlib import Path

import pytest
from config_hierarchy import HierarchyError, UnsupportedFormatError

from tdoc_crawler.config import build_hierarchy, discover_config_paths, load_config, overlay
from tdoc_crawler.config.hierarchy import PROJECT_FILES, translate_error
from tdoc_crawler.config.sources import ConfigLoadError


class TestBuildHierarchy:
    """Test the project hierarchy layout."""

    def test_matches_the_project_layout(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The hierarchy exposes the project, user and system scopes."""
        monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)

        hierarchy = build_hierarchy()

        assert hierarchy.project_dirs == (Path(".config") / "3gpp-crawler",)
        assert hierarchy.user_dirs == (Path(".config") / "3gpp-crawler",)
        assert hierarchy.project_files == PROJECT_FILES
        assert hierarchy.system_dirs == (Path("/etc") / "3gpp-crawler",)


class TestDiscoverConfigPaths:
    """Test discovery through the adapter."""

    def test_orders_project_files_before_user_files(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Project files come first; the user scope comes last."""
        monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
        project_dir = tmp_path / "project"
        home_dir = tmp_path / "home"
        project_dir.mkdir()
        home_dir.mkdir()

        project_file = project_dir / "3gpp-crawler.toml"
        project_config = project_dir / ".config" / "3gpp-crawler" / "config.toml"
        user_config = home_dir / ".config" / "3gpp-crawler" / "config.toml"
        for config_file in (project_file, project_config, user_config):
            config_file.parent.mkdir(parents=True, exist_ok=True)
            config_file.write_text("[http]\ntimeout = 10\n")

        paths = discover_config_paths(cwd=project_dir, home=home_dir)

        assert paths.index(project_file) < paths.index(project_config)
        assert paths.index(project_config) < paths.index(user_config)


class TestErrorTranslation:
    """Test conversion of library errors."""

    def test_uses_the_path_the_error_carries(self, tmp_path: Path) -> None:
        """A typed error reports its own file."""
        bad_file = tmp_path / "bad.yaml"
        error = UnsupportedFormatError("unsupported format", extension=".yaml", path=bad_file)

        translated = translate_error(error)

        assert isinstance(translated, ConfigLoadError)
        assert translated.config_file == bad_file
        assert "unsupported format" in translated.reason

    def test_falls_back_to_an_explicit_path(self, tmp_path: Path) -> None:
        """A generic error uses the supplied file."""
        config_file = tmp_path / "config.toml"

        translated = translate_error(HierarchyError("cannot read"), path=config_file)

        assert translated.config_file == config_file
        assert translated.reason == "cannot read"


class TestLoadAndOverlay:
    """Test the loading and merging wrappers."""

    def test_prefers_the_first_file(self, tmp_path: Path) -> None:
        """The closest file wins and lower files still contribute new keys."""
        high = tmp_path / "high.toml"
        low = tmp_path / "low.toml"
        high.write_text("[http]\ntimeout = 5\n")
        low.write_text("[http]\ntimeout = 9\ncache_ttl = 60\n")

        merged = overlay(load_config([high, low]))

        assert merged.data["http"] == {"timeout": 5, "cache_ttl": 60}
