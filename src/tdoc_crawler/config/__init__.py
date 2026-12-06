"""Configuration management for 3GPP Crawler."""

from __future__ import annotations

from tdoc_crawler.config.cache_manager import (
    DEFAULT_CHECKOUT_DIRNAME,
    DEFAULT_DATABASE_FILENAME,
    DEFAULT_HTTP_CACHE_FILENAME,
    CacheManager,
    CacheManagerNotRegisteredError,
    resolve_cache_manager,
)
from tdoc_crawler.config.env_vars import TOML_PATH_TO_ENV_VAR, ConfigEnvVar
from tdoc_crawler.config.hierarchy import (
    build_hierarchy,
    discover_config_paths,
    load_config,
    overlay,
)
from tdoc_crawler.config.resolution import (
    ConfigFileProblem,
    ResolvedConfig,
    resolve_config,
)
from tdoc_crawler.config.settings import (
    CheckoutConfig,
    CrawlConfig,
    CredentialsConfig,
    ExtractConfig,
    HttpConfig,
    PathConfig,
    ThreeGPPConfig,
)
from tdoc_crawler.config.sources import (
    ConfigLoadError,
    discover_config_files,
    load_config_file,
    merge_configs,
)

__all__ = [
    "DEFAULT_CHECKOUT_DIRNAME",
    "DEFAULT_DATABASE_FILENAME",
    "DEFAULT_HTTP_CACHE_FILENAME",
    "TOML_PATH_TO_ENV_VAR",
    # CacheManager
    "CacheManager",
    "CacheManagerNotRegisteredError",
    # Settings
    "CheckoutConfig",
    # Config sources
    "ConfigEnvVar",
    "ConfigFileProblem",
    "ConfigLoadError",
    "CrawlConfig",
    "CredentialsConfig",
    "ExtractConfig",
    "HttpConfig",
    "PathConfig",
    "ResolvedConfig",
    "ThreeGPPConfig",
    "build_hierarchy",
    "discover_config_files",
    "discover_config_paths",
    "load_config",
    "load_config_file",
    "merge_configs",
    "overlay",
    "resolve_cache_manager",
    "resolve_config",
]
