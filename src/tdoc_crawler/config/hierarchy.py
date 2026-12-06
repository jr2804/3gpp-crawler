"""Adapter between the project layout and ``config-hierarchy``.

The library owns discovery, parsing, interpolation and merging. This module
wires the project's directory names and file order into a ``Hierarchy`` and
keeps the project's error type at the boundary.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

from config_hierarchy import ConfigFile, Hierarchy, HierarchyError, MergedConfig, Overlay, load

from tdoc_crawler.config.errors import ConfigLoadError

PROJECT_DIR_NAME = "3gpp-crawler"
"""Application name used for every scope of the hierarchy."""

PROJECT_FILES = (
    "3gpp-crawler.toml",
    ".3gpp-crawler/config.toml",
    ".config/3gpp-crawler.toml",
    ".config/.3gpp-crawler/config.toml",
)
"""Project config files, highest precedence first."""


def build_hierarchy() -> Hierarchy:
    """Return the project hierarchy.

    The project files are listed highest precedence first because
    ``config-hierarchy`` resolves the first entry as the winner. The order
    reproduces the legacy locations and keeps every file's local variants in
    its own group.

    Returns:
        The hierarchy for the 3GPP crawler project.
    """
    return Hierarchy.for_app(
        PROJECT_DIR_NAME,
        system_root=Path("/etc"),
        project_files=PROJECT_FILES,
    )


def discover_config_paths(cwd: Path | None = None, home: Path | None = None) -> list[Path]:
    """Discover the existing configuration files, highest precedence first.

    Args:
        cwd: Directory used for project and parent search. Defaults to the
            current working directory.
        home: Directory used for the user scope. Defaults to the current
            user's home directory.

    Returns:
        The existing configuration files, the closest one first.
    """
    return build_hierarchy().discover(cwd=cwd, home=home)


def load_config(
    paths: Sequence[Path],
    *,
    interpolate: bool = False,
    strict: bool = True,
    env: Mapping[str, str] | None = None,
) -> MergedConfig:
    """Read configuration files, keeping the given order.

    Args:
        paths: Configuration files, highest precedence first.
        interpolate: Replace ``${VAR}`` placeholders in string values.
        strict: Raise when a placeholder has no value; otherwise leave it.
        env: Variables used for interpolation. Defaults to the process
            environment.

    Returns:
        The parsed files in the same order.
    """
    return load(paths, interpolate=interpolate, strict=strict, env=env)


def merge_documents(configs: Sequence[Mapping[str, object]]) -> dict[str, object]:
    """Merge parsed documents with the library's closest-wins overlay.

    Args:
        configs: Documents in precedence order, lowest first.

    Returns:
        The merged document.
    """
    files = tuple(ConfigFile(path=Path(f"<config:{index}>"), data=document) for index, document in enumerate(reversed(configs)) if document)
    if not files:
        return {}
    return dict(MergedConfig(files=files).overlay().data)


def overlay(config: MergedConfig) -> Overlay:
    """Deep-merge loaded configuration files and record their provenance.

    Args:
        config: Files returned by :func:`load_config`.

    Returns:
        The merged document and the origin of every value.
    """
    return config.overlay()


def translate_error(exc: HierarchyError, *, path: Path | None = None) -> ConfigLoadError:
    """Convert a library error into the project's configuration error.

    Args:
        exc: Error raised while discovering or loading configuration.
        path: File to report when the error does not carry one itself.

    Returns:
        The equivalent :class:`ConfigLoadError`.
    """
    failing_path = path or getattr(exc, "path", None)
    if failing_path is None:
        failing_path = Path("<config>")
    return ConfigLoadError(failing_path, str(exc))


__all__ = [
    "PROJECT_DIR_NAME",
    "PROJECT_FILES",
    "build_hierarchy",
    "discover_config_paths",
    "load_config",
    "merge_documents",
    "overlay",
    "translate_error",
]
