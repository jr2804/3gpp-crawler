"""Configuration settings for 3GPP Crawler using pydantic-settings.

This module provides the ThreeGPPConfig class with nested models for:
- PathConfig: File system paths (cache, checkout)
- HttpConfig: HTTP caching and request behavior
- CredentialsConfig: Portal authentication credentials
- CrawlConfig: Crawling behavior and filters

All paths default to sensible defaults but can be overridden via
environment variables with the TDC_ prefix.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import AliasChoices, BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from tdoc_crawler.config.env_vars import ConfigEnvVar
from tdoc_crawler.config.resolution import ResolvedConfig, resolve_config
from tdoc_crawler.config.sources import discover_config_files, load_config_file, merge_configs
from tdoc_crawler.models.main_files import MainFileSelector

# Default values (not constants - just module-level defaults)
# Actual paths are resolved by CacheManager at runtime
_DEFAULT_CACHE_DIR_STR = "~/.3gpp-crawler"
_DEFAULT_DATABASE_FILENAME = "3gpp_crawler.db"
_DEFAULT_HTTP_CACHE_FILENAME = "http-cache-v2.sqlite3"
_DEFAULT_CHECKOUT_DIRNAME = "checkout"


class PathConfig(BaseSettings):
    """File system path configuration.

    Provides paths for cache directory, database, and checkout.
    All paths support ~ expansion and are resolved to absolute paths.
    """

    model_config = SettingsConfigDict(env_prefix="TDC_", env_nested_delimiter="_", extra="ignore")

    cache_dir: Path = Field(
        default_factory=lambda: Path(_DEFAULT_CACHE_DIR_STR).expanduser().resolve(),
        validation_alias=AliasChoices(ConfigEnvVar.TDC_CACHE_DIR.name, "cache_dir"),
        description="Root cache directory for storing downloaded files and metadata",
    )

    @property
    def db_file(self) -> Path:
        """Path to the SQLite database file."""
        return self.cache_dir / _DEFAULT_DATABASE_FILENAME

    @property
    def http_cache_file(self) -> Path:
        """Path to the HTTP cache database file."""
        return self.cache_dir / _DEFAULT_HTTP_CACHE_FILENAME

    @property
    def checkout_dir(self) -> Path:
        """Path to the checkout directory for documents."""
        return self.cache_dir / _DEFAULT_CHECKOUT_DIRNAME

    @field_validator("cache_dir", mode="before")
    @classmethod
    def _resolve_cache_dir(cls, cache_dir: str | Path | None) -> Path:
        """Resolve and validate the cache directory path."""
        if cache_dir is None:
            return Path(_DEFAULT_CACHE_DIR_STR).expanduser().resolve()
        if isinstance(cache_dir, str):
            cache_dir = Path(cache_dir)
        return cache_dir.expanduser().resolve()


class HttpConfig(BaseSettings):
    """HTTP client and caching configuration.

    Controls HTTP request behavior including timeouts, retries,
    and caching behavior for web requests.
    """

    model_config = SettingsConfigDict(env_prefix="", env_nested_delimiter="_", extra="ignore")

    cache_ttl: int = Field(
        default=7200,
        ge=0,
        validation_alias=AliasChoices(ConfigEnvVar.HTTP_CACHE_TTL.name, "cache_ttl"),
        description="Time-to-live for HTTP cache entries in seconds",
    )
    cache_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices(ConfigEnvVar.HTTP_CACHE_ENABLED.name, "cache_enabled"),
        description="Enable HTTP response caching",
    )
    verify_ssl: bool = Field(
        default=True,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_VERIFY_SSL.name, "verify_ssl"),
        description="Verify SSL certificates for HTTPS requests",
    )
    max_retries: int = Field(
        default=3,
        ge=0,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_MAX_RETRIES.name, "max_retries"),
        description="Maximum number of retry attempts for failed requests",
    )
    cache_max_bytes: int = Field(
        default=2 * 1024**3,
        ge=0,
        validation_alias=AliasChoices(ConfigEnvVar.HTTP_CACHE_MAX_BYTES.name, "cache_max_bytes"),
        description="Maximum live size of the HTTP cache database in bytes (0 = unlimited)",
    )
    timeout: int = Field(
        default=30,
        ge=1,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_TIMEOUT.name, "timeout"),
        description="HTTP request timeout in seconds",
    )

    @field_validator("cache_ttl", "cache_max_bytes", "max_retries", "timeout", mode="before")
    @classmethod
    def _parse_int(cls, value: str | int | None) -> int:
        """Parse integer values from environment strings."""
        if value is None:
            return 0
        if isinstance(value, str):
            value = value.strip()
            return int(value) if value else 0
        return int(value)

    @field_validator("cache_enabled", "verify_ssl", mode="before")
    @classmethod
    def _parse_bool(cls, value: bool | str | None) -> bool:
        """Parse boolean values from environment strings."""
        if value is None:
            return False
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            value = value.strip().lower()
            return value in ("true", "1", "yes", "on", "t", "y")
        return bool(value)


class CredentialsConfig(BaseSettings):
    """Portal authentication credentials.

    Stores credentials for accessing protected resources like the 3GPP portal.
    """

    model_config = SettingsConfigDict(env_prefix="TDC_EOL_", env_nested_delimiter="_", extra="ignore")

    username: str | None = Field(
        default=None,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_EOL_USERNAME.name, "username"),
        description="Username for ETSI Online (EOL) portal authentication",
    )
    password: str | None = Field(
        default=None,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_EOL_PASSWORD.name, "password"),
        description="Password for ETSI Online (EOL) portal authentication",
    )
    prompt: str | None = Field(
        default=None,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_EOL_PROMPT.name, "prompt"),
        description="Custom prompt message for interactive credential entry",
    )

    @property
    def has_credentials(self) -> bool:
        """Check if both username and password are set."""
        return bool(self.username and self.password)


class CrawlConfig(BaseSettings):
    """Crawling behavior and filter configuration.

    Controls which documents are crawled based on working groups,
    date ranges, and other filters.
    """

    model_config = SettingsConfigDict(env_prefix="TDC_CRAWL_", env_nested_delimiter="_", extra="ignore")

    working_group: str | None = Field(
        default=None,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_WORKING_GROUP.name, "working_group"),
        description="Filter by working group (e.g., S4, RAN1, CT3)",
    )
    sub_group: str | None = Field(
        default=None,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_SUB_GROUP.name, "sub_group"),
        description="Filter by sub-working group",
    )
    date_start: str | None = Field(
        default=None,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_START_DATE.name, "date_start"),
        description="Start date filter (YYYY-MM-DD, YYYY-MM, or YYYY format)",
    )
    date_end: str | None = Field(
        default=None,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_END_DATE.name, "date_end"),
        description="End date filter (YYYY-MM-DD, YYYY-MM, or YYYY format)",
    )
    refresh_lookback_days: int = Field(
        default=14,
        ge=1,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_REFRESH_LOOKBACK_DAYS.name, "refresh_lookback_days"),
        description="Number of past days of meetings to re-scan on `tdoc refresh` (meetings that started within this window, including concluded ones)",
    )
    limit: int = Field(
        default=1000,
        ge=1,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_LIMIT_TDOCS.name, "limit"),
        description="Maximum number of TDocs to crawl per run",
    )
    limit_meetings: int | None = Field(
        default=None,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_LIMIT_MEETINGS.name, "limit_meetings"),
        description="Maximum meetings to crawl overall (negative = newest N)",
    )
    limit_meetings_per_subwg: int | None = Field(
        default=None,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_LIMIT_MEETINGS_PER_SUBWG.name, "limit_meetings_per_subwg"),
        description="Per sub-WG meeting limit (negative = newest N)",
    )
    limit_subwgs: int | None = Field(
        default=None,
        description="Maximum sub-working groups to process",
    )
    workers: int = Field(
        default=4,
        ge=1,
        le=32,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_WORKERS.name, "workers"),
        description="Number of concurrent workers for crawling",
    )


class CheckoutConfig(BaseSettings):
    """Checkout behaviour: how the main file of a TDoc archive is picked.

    A stored manual override always wins; ``selector`` only controls the
    automatic fallback chain (heuristic ranking, or the optional System One
    decision model before it).
    """

    model_config = SettingsConfigDict(env_prefix="TDC_CHECKOUT_", env_nested_delimiter="_", extra="ignore")

    selector: MainFileSelector = Field(
        default=MainFileSelector.HEURISTIC,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_CHECKOUT_SELECTOR.name, "selector"),
        description="Main-file strategy: heuristic | decision_model | manual",
    )
    max_model_candidates: int = Field(
        default=20,
        ge=1,
        le=200,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_CHECKOUT_MAX_MODEL_CANDIDATES.name, "max_model_candidates"),
        description="Maximum archive members sent to the decision model as choices",
    )
    systemone_base_url: str = Field(
        default="https://api.typesafe.ai",
        validation_alias=AliasChoices(ConfigEnvVar.TDC_CHECKOUT_SYSTEMONE_BASE_URL.name, "systemone_base_url"),
        description="Base URL of the TypeSafe System One API",
    )
    systemone_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_CHECKOUT_SYSTEMONE_API_KEY.name, "TYPESAFE_API_KEY", "systemone_api_key"),
        description="TypeSafe API key (TDC_CHECKOUT_SYSTEMONE_API_KEY or TYPESAFE_API_KEY)",
    )
    systemone_model: str = Field(
        default="jev-latest",
        validation_alias=AliasChoices(ConfigEnvVar.TDC_CHECKOUT_SYSTEMONE_MODEL.name, "systemone_model"),
        description="System One model alias used for main-file decisions",
    )
    systemone_min_confidence: float = Field(
        default=0.7,
        ge=0.0,
        le=1.0,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_CHECKOUT_SYSTEMONE_MIN_CONFIDENCE.name, "systemone_min_confidence"),
        description="Minimum answer confidence before the model's pick replaces the heuristic",
    )
    systemone_timeout: float = Field(
        default=30.0,
        gt=0,
        validation_alias=AliasChoices(ConfigEnvVar.TDC_CHECKOUT_SYSTEMONE_TIMEOUT.name, "systemone_timeout"),
        description="Timeout in seconds for decision-model requests",
    )


class ExtractConfig(BaseModel):
    """Archive extraction behaviour for downloaded TDoc zips.

    Config-file only by design: no CLI option and no environment variable is
    generated for these settings, because they describe how files land on
    disk rather than how a single run behaves.

    Exclusion patterns use gitignore syntax and layer on top of the
    ``<cache-dir>/clutter-ignore`` file (macOS/Windows/Office clutter).
    """

    flatten_single_root: bool = Field(
        default=True,
        description=(
            "When an archive wraps every entry in one top-level folder (e.g. "
            "S4-262108/S4-262108.docx), extract that folder's contents directly "
            "into the TDoc directory"
        ),
    )
    exclude: list[str] = Field(
        default_factory=lambda: [".git/", ".hg/", ".svn/"],
        description=("Extra gitignore-style patterns whose archive members are never extracted; clutter-ignore patterns still apply"),
    )


class ThreeGPPConfig(BaseSettings):
    """Main configuration class for 3GPP Crawler.

    Aggregates all configuration sub-models:
    - path: File system paths
    - http: HTTP client and caching behavior
    - credentials: Portal authentication
    - crawl: Crawling filters and limits
    - checkout: Main-file selection strategy and decision-model settings
    - extract: Archive extraction (flattening and skip patterns), config file only

    Configuration can be overridden via environment variables with the
    appropriate prefixes (TDC_, TDC_EOL_, TDC_CRAWL_, TDC_CHECKOUT_).
    """

    model_config = SettingsConfigDict(
        env_prefix="TDC_",
        env_nested_delimiter="_",
        extra="ignore",
    )

    path: PathConfig = Field(default_factory=PathConfig)
    http: HttpConfig = Field(default_factory=HttpConfig)
    credentials: CredentialsConfig = Field(default_factory=CredentialsConfig)
    crawl: CrawlConfig = Field(default_factory=CrawlConfig)
    checkout: CheckoutConfig = Field(default_factory=CheckoutConfig)
    extract: ExtractConfig = Field(default_factory=ExtractConfig)

    def ensure_paths(self) -> None:
        """Ensure all configured paths exist on the filesystem.

        Creates parent directories as needed.
        """
        self.path.cache_dir.mkdir(parents=True, exist_ok=True)
        self.path.checkout_dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_settings(
        cls,
        config_file: Path | str | None = None,
        cwd: Path | str | None = None,
    ) -> ThreeGPPConfig:
        """Create a ThreeGPPConfig instance with config file and environment values.

        Config precedence (highest to lowest):
        1. CLI explicit config_file parameter
        2. Discovered config files (later override earlier)
        3. Environment variables (TDC_*)
        4. Hard-coded defaults

        Args:
            config_file: Explicit path to a config file. If provided, only this
                file is loaded (no discovery).
            cwd: Working directory for project-level config discovery.
                 Defaults to current working directory.

        Returns:
            A validated ThreeGPPConfig instance.
        """
        cwd_path = Path(cwd) if cwd is not None else Path.cwd()

        if config_file:
            config_path = Path(config_file)
            merged = load_config_file(config_path)
        else:
            discovered = discover_config_files(cwd=cwd_path)
            configs = [load_config_file(p) for p in discovered]
            merged = merge_configs(configs)

        return cls.model_validate(merged)

    @classmethod
    def resolve(
        cls,
        config_file: Path | str | None = None,
        cwd: Path | str | None = None,
        home: Path | str | None = None,
    ) -> ResolvedConfig[ThreeGPPConfig]:
        """Resolve configuration while keeping the provenance of every value.

        This is :meth:`from_settings` plus the source information used by
        ``config show --sources`` and ``config doctor``. Use
        :meth:`from_settings` when only the validated model is needed.

        Args:
            config_file: Explicit path to a config file. If provided, only this
                file is loaded (no discovery).
            cwd: Working directory for project-level config discovery.
            home: Home directory for the global scope.

        Returns:
            The validated configuration with its settings and locations.
        """
        return resolve_config(cls, config_file=config_file, cwd=cwd, home=home)


# Backward-compatible alias — remove after all consumers are updated
TDocCrawlerConfig = ThreeGPPConfig

__all__ = [
    "CrawlConfig",
    "CredentialsConfig",
    "HttpConfig",
    "PathConfig",
    "TDocCrawlerConfig",
    "ThreeGPPConfig",
]
