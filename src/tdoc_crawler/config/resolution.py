"""Resolve configuration with provenance for the CLI.

The loader in :mod:`tdoc_crawler.config.sources` merges documents without
keeping track of where each value came from. This module builds the same
merged document while retaining the library's ``Setting`` provenance and the
searched ``Location`` list, so ``config show --sources`` and ``config doctor``
can explain the result.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from config_hierarchy import ConfigFile, Location, MergedConfig, Setting
from pydantic import BaseModel

from tdoc_crawler.config.errors import ConfigLoadError
from tdoc_crawler.config.hierarchy import build_hierarchy
from tdoc_crawler.config.sources import ConfigDocument, discover_config_files, load_config_file


@dataclass(frozen=True)
class ConfigFileProblem:
    """A discovered config file that could not be read or parsed."""

    path: Path
    """File that failed."""

    reason: str
    """Human-readable failure reason."""


@dataclass(frozen=True)
class ResolvedConfig[ConfigT]:
    """Validated configuration together with where it came from."""

    config: ConfigT
    """Validated configuration model."""

    settings: tuple[Setting, ...]
    """One entry per merged value, with the winning file and the losers."""

    locations: tuple[Location, ...]
    """Every location the hierarchy searched, closest first."""

    used_files: tuple[Path, ...] = ()
    """Files that parsed successfully and contributed at least one value."""

    problems: tuple[ConfigFileProblem, ...] = ()
    """Files that could not be read or parsed."""


def resolve_config[ConfigT: BaseModel](
    config_cls: type[ConfigT],
    config_file: Path | str | None = None,
    cwd: Path | str | None = None,
    home: Path | str | None = None,
) -> ResolvedConfig[ConfigT]:
    """Resolve configuration files and keep the provenance of every value.

    Args:
        config_cls: Configuration model class to validate the merged document.
        config_file: Explicit file. If provided, discovery is skipped.
        cwd: Working directory for project-level discovery.
        home: Home directory for the user scope.

    Returns:
        The validated configuration, its settings, the searched locations and
        any per-file problems.

    Raises:
        pydantic.ValidationError: If the merged document does not validate.
    """
    cwd_path = Path(cwd) if cwd is not None else Path.cwd()
    home_path = Path(home) if home is not None else None
    hierarchy = build_hierarchy()

    if config_file is not None:
        paths = [Path(config_file)]
        locations = (Location(path=paths[0], scope="explicit", local=False, dropin=False),)
    else:
        paths = discover_config_files(cwd=cwd_path, home=home_path)
        locations = tuple(hierarchy.locations(cwd=cwd_path, home=home_path))

    documents: list[tuple[Path, ConfigDocument]] = []
    problems: list[ConfigFileProblem] = []
    for path in paths:
        try:
            document = load_config_file(path)
        except ConfigLoadError as exc:
            problems.append(ConfigFileProblem(path=path, reason=str(exc)))
            continue
        if document:
            documents.append((path, document))

    files = tuple(ConfigFile(path=path, data=document) for path, document in reversed(documents))
    overlay = MergedConfig(files=files).overlay()
    config = config_cls.model_validate(overlay.data)
    return ResolvedConfig(
        config=config,
        settings=overlay.settings,
        locations=locations,
        used_files=tuple(path for path, _ in documents),
        problems=tuple(problems),
    )


__all__ = [
    "ConfigFileProblem",
    "ResolvedConfig",
    "resolve_config",
]
