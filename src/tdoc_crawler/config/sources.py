"""Configuration file discovery, loading, and merging.

A thin façade over :mod:`tdoc_crawler.config.hierarchy`: the library owns
discovery, parsing, interpolation and merging; this module keeps the public
functions and the observable behaviour the rest of the project relies on.

Precedence (highest to lowest):
1. CLI option value (explicit --config)
2. Discovered config files (later override earlier)
3. Environment variables (TDC_*)
4. Hard-coded defaults

Discovery Order (lowest to highest precedence):
- Global: ~/.config/3gpp-crawler/config.toml
- Global conf.d: ~/.config/3gpp-crawler/conf.d/* (alphabetical)
- Project-level (CWD relative):
  - .config/3gpp-crawler/conf.d/*.toml
  - .config/3gpp-crawler/config.toml
  - .config/.3gpp-crawler/conf.d/*.toml (legacy drop-in shim)
  - .config/.3gpp-crawler/config.toml
  - .config/3gpp-crawler.toml
  - .3gpp-crawler/config.toml
  - 3gpp-crawler.toml
  - .3gpp-crawler.toml
  - 3gpp-crawler.local.toml
  - .3gpp-crawler.local.toml (highest project precedence)
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping, Sequence
from datetime import date, datetime, time
from pathlib import Path
from typing import cast

import yaml
from config_hierarchy import HierarchyError, UnsupportedFormatError
from yaml.scanner import ScannerError

from tdoc_crawler.config.errors import ConfigLoadError
from tdoc_crawler.config.hierarchy import discover_config_paths, load_config, merge_documents
from tdoc_crawler.utils.json_types import JSONScalar

type ConfigValue = JSONScalar | date | datetime | time | Sequence[ConfigValue] | Mapping[str, ConfigValue]
"""A value that can appear in a configuration file (TOML, YAML or JSON)."""

type ConfigSection = Mapping[str, ConfigValue]
"""One configuration section (e.g. ``[http]``) with its keys and values."""

type ConfigDocument = Mapping[str, ConfigValue]
"""A parsed configuration file: top-level keys mapped to their values."""


_ENV_VAR_PATTERN = re.compile(r"\$(\$?)\{([^}]+)\}")

_PROJECT_RANK: dict[tuple[str, ...], int] = {
    (".config", "3gpp-crawler", "config.toml"): 2,
    (".config", ".3gpp-crawler", "config.toml"): 4,
    (".config", "3gpp-crawler.toml"): 5,
    (".3gpp-crawler", "config.toml"): 6,
    ("3gpp-crawler.toml",): 7,
    (".3gpp-crawler.toml",): 8,
    ("3gpp-crawler.local.toml",): 9,
    (".3gpp-crawler.local.toml",): 10,
}


def discover_config_files(cwd: Path | None = None, home: Path | None = None) -> list[Path]:
    """Discover configuration files in precedence order (lowest first).

    The hierarchy library resolves the canonical locations; the legacy
    ``.config/.3gpp-crawler/conf.d`` drop-in directory is inserted at its old
    rank between the canonical project directory and
    ``.config/.3gpp-crawler/config.toml``. Missing files are skipped.

    Args:
        cwd: Working directory for project-level config search.
             Defaults to current working directory.
        home: Home directory for the global scope. Defaults to the current
             user's home directory.

    Returns:
        List of Path objects in discovery order (lowest precedence first).
    """
    cwd_dir = Path(cwd) if cwd is not None else Path.cwd()
    files = list(reversed(discover_config_paths(cwd=cwd_dir, home=home)))

    legacy_dropins = _conf_d_files(cwd_dir / ".config" / ".3gpp-crawler" / "conf.d")
    if legacy_dropins:
        insert_at = _legacy_insert_index(files, cwd_dir)
        files[insert_at:insert_at] = legacy_dropins

    return files


def _conf_d_files(directory: Path) -> list[Path]:
    """Return alphabetically sorted config files from a conf.d directory."""
    if not directory.is_dir():
        return []
    return [config_file for config_file in sorted(directory.iterdir()) if config_file.suffix.lower() in {".toml", ".yaml", ".yml", ".json"}]


def _legacy_insert_index(files: list[Path], cwd_dir: Path) -> int:
    """Return the slot for the legacy drop-in directory.

    It ranks above the canonical project directory and below
    ``.config/.3gpp-crawler/config.toml``.
    """
    for index, path in enumerate(files):
        rank = _project_rank(path, cwd_dir)
        if rank is not None and rank > 3:
            return index
    return len(files)


def _project_rank(path: Path, cwd_dir: Path) -> int | None:
    """Return the project precedence rank of a discovered path, if any."""
    try:
        parts = path.resolve().relative_to(cwd_dir.resolve()).parts
    except ValueError:
        return None
    if parts[:3] == (".config", "3gpp-crawler", "conf.d"):
        return 1
    return _PROJECT_RANK.get(parts)


def load_config_file(config_file: Path) -> ConfigDocument:
    """Load a single config file and return its contents as a dict.

    Supports TOML (.toml), YAML (.yaml, .yml), and JSON (.json) formats.
    Environment variable interpolation is applied to string values.

    Args:
        config_file: Path to the config file.

    Returns:
        Dictionary of config sections. Empty dict if file not found.

    Raises:
        ConfigLoadError: If the file cannot be parsed or has permission issues.
    """
    if not config_file.is_file():
        return {}

    suffix = config_file.suffix.lower()
    try:
        if suffix == ".toml":
            data = _load_toml(config_file)
        elif suffix in {".yaml", ".yml"}:
            data = _interpolate_env_vars(_coerce_config_value(_load_yaml(config_file)))
        elif suffix == ".json":
            data = _interpolate_env_vars(_coerce_config_value(_load_json(config_file)))
        else:
            _raise_unsupported(config_file, suffix)
    except ConfigLoadError:
        raise
    except PermissionError as e:
        raise ConfigLoadError(config_file, f"Permission denied: {e}") from e
    except (HierarchyError, ValueError, json.JSONDecodeError) as e:
        raise ConfigLoadError(config_file, f"Parse error: {e}") from e

    return _to_config_document(config_file, data)


def _raise_unsupported(config_file: Path, suffix: str) -> None:
    """Raise the project error for a file the library cannot parse."""
    try:
        load_config([config_file])
    except UnsupportedFormatError as exc:
        raise ConfigLoadError(config_file, f"Unsupported file format: {exc.extension}") from exc
    raise ConfigLoadError(config_file, f"Unsupported file format: {suffix}")


def _to_config_document(config_file: Path, data: ConfigValue) -> ConfigDocument:
    """Narrow parsed config data to the document shape.

    Args:
        config_file: Path of the file the data came from (for error messages).
        data: Parsed configuration data.

    Returns:
        The configuration document.

    Raises:
        ConfigLoadError: If the root is not a mapping.
    """
    if not isinstance(data, dict):
        raise ConfigLoadError(config_file, f"Expected dict at root, got {type(data).__name__}")
    return data


def _load_toml(config_file: Path) -> ConfigValue:
    """Load a TOML config file through the hierarchy library."""
    merged = load_config([config_file], interpolate=True, strict=False)
    data = merged.files[0].data if merged.files else {}
    return _coerce_config_value(data)


def _load_yaml(config_file: Path) -> ConfigValue:
    """Parse a YAML config file."""
    with config_file.open("r", encoding="utf-8") as f:
        try:
            data = yaml.safe_load(f)
        except ScannerError as e:
            raise ConfigLoadError(config_file, f"Parse error: {e}") from e
    return data if data is not None else {}


def _load_json(config_file: Path) -> ConfigValue:
    """Parse a JSON config file."""
    with config_file.open("r", encoding="utf-8") as f:
        return json.load(f)


def _coerce_config_value(value: object) -> ConfigValue:
    """Convert parsed config data into the precise config value shape.

    Args:
        value: Parsed configuration data of unknown provenance.

    Returns:
        The value converted to :data:`ConfigValue`.

    Raises:
        ValueError: If the data contains a type that config files cannot hold.
    """
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (date, datetime, time)):
        return value
    if isinstance(value, list):
        return [_coerce_config_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _coerce_config_value(item) for key, item in value.items()}
    msg = f"Unsupported config value type: {type(value).__name__}"
    raise ValueError(msg)


def _interpolate_env_vars(value: ConfigValue) -> ConfigValue:
    """Recursively interpolate ``${ENV_VAR}`` patterns in string values.

    ``${VAR:-default}`` falls back to ``default`` when ``VAR`` is unset or
    empty, ``$${VAR}`` is the literal ``${VAR}``, and an unset variable
    without a default is left in place.

    Args:
        value: The value to interpolate (may be nested).

    Returns:
        The value with environment variables interpolated.
    """
    if isinstance(value, str):
        return _ENV_VAR_PATTERN.sub(_replace_env_var, value)
    if isinstance(value, dict):
        return {key: _interpolate_env_vars(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_interpolate_env_vars(item) for item in value]
    return value


def _replace_env_var(match: re.Match[str]) -> str:
    """Replace one ``${...}`` placeholder with its environment value."""
    escaped, expression = match.groups()
    if escaped:
        return "${" + expression + "}"

    name, separator, default = expression.partition(":-")
    env_value = os.environ.get(name)
    if separator:
        return env_value if env_value else default
    return env_value if env_value is not None else match.group(0)


def merge_configs(configs: Sequence[ConfigDocument]) -> ConfigDocument:
    """Deep merge multiple config dictionaries.

    Later configs override earlier ones. Nested dicts are merged recursively.
    Lists are replaced entirely (not appended).

    Args:
        configs: List of config dictionaries to merge, in precedence order
                 (lowest first, so later items override earlier).

    Returns:
        Merged configuration dictionary.

    Example:
        >>> merge_configs([{"path": {"cache_dir": "/default"}}, {"path": {"cache_dir": "/override"}}])
        {'path': {'cache_dir': '/override'}}
    """
    return cast("ConfigDocument", merge_documents(configs))


__all__ = [
    "ConfigDocument",
    "ConfigLoadError",
    "ConfigSection",
    "ConfigValue",
    "discover_config_files",
    "load_config_file",
    "merge_configs",
]
