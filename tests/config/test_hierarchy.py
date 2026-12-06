"""Tests for the config-hierarchy adapter."""

from __future__ import annotations

from pathlib import Path

import pytest

from tdoc_crawler.config import build_hierarchy, discover_config_paths, load_config
from tdoc_crawler.config.hierarchy import PROJECT_FILES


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


class TestLoadConfig:
    """Test the loading wrapper."""

    def test_prefers_the_first_file(self, tmp_path: Path) -> None:
        """The closest file wins and lower files still contribute new keys."""
        high = tmp_path / "high.toml"
        low = tmp_path / "low.toml"
        high.write_text("[http]\ntimeout = 5\n")
        low.write_text("[http]\ntimeout = 9\ncache_ttl = 60\n")

        merged = load_config([high, low]).overlay()

        assert merged.data["http"] == {"timeout": 5, "cache_ttl": 60}
