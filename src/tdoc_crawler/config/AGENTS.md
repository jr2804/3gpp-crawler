# Config — Configuration Management

Two complementary systems: `ThreeGPPConfig` (settings) and `CacheManager` (runtime paths).

## ThreeGPPConfig (pydantic-settings)

Type-safe configuration from files and env vars. Alias: `TDocCrawlerConfig`.

```python
from tdoc_crawler.config import ThreeGPPConfig

config = ThreeGPPConfig.from_settings()  # auto-discover
config = ThreeGPPConfig.from_settings(config_file=...)  # explicit file

config.path.cache_dir  # Path to cache directory
config.http.timeout  # HTTP timeout
config.credentials.username  # Portal credentials
config.crawl.workers  # Concurrent workers
```

**Config discovery** (later overrides earlier; implemented in `config/sources.py`):

1. Global: `~/.config/3gpp-crawler/config.toml`, then `~/.config/3gpp-crawler/conf.d/*.toml` (alphabetical)
1. Project (CWD): `.config/.3gpp-crawler/conf.d/*.toml`, `.config/.3gpp-crawler/config.toml`, `.config/3gpp-crawler.toml`, `.3gpp-crawler/config.toml`, `.3gpp-crawler.toml`, `3gpp-crawler.toml` (highest project precedence)

**config-hierarchy adapter:** `config/hierarchy.py` owns the future
discovery/merge wiring — `PROJECT_DIR_NAME`, `PROJECT_FILES` (highest
precedence first), `build_hierarchy()`, `discover_config_paths()`,
`load_config()`, `overlay()` and `translate_error()`. `sources.py` is still the
live path; route new work through the adapter and do not add a second
discovery or merge implementation. The dependency is a git pin because the
required upstream fixes are unreleased, so `uv sync` builds it from source.

**Precedence:** CLI args > Config file > Env vars > Defaults

**Env var prefixes:** `TDC_*`, `TDC_EOL_*`, `TDC_CRAWL_*`, `TDC_CHECKOUT_*`,
`HTTP_CACHE_*`

`CheckoutConfig` (`checkout:`, `env_prefix="TDC_CHECKOUT_"`) configures
main-document selection for TDoc archives: `selector` (`heuristic` |
`decision_model` | `manual`, `MainFileSelector` in `models/main_files.py`;
`manual` disables heuristic and model selection entirely),
`max_model_candidates`, and the TypeSafe System One API settings
(`systemone_base_url`, `systemone_api_key` — also read from `TYPESAFE_API_KEY`,
`systemone_model`, `systemone_min_confidence`, `systemone_timeout`). Selection
logic lives in `tdocs/operations/main_file.py`, never in config.

`CrawlConfig.refresh_lookback_days` (`crawl.refresh_lookback_days`, default 14,
min 1) is the only relative-date setting: `tdoc refresh` uses it to select
meetings that started within that many days, including concluded meetings.
Keep absolute date filters (`date_start`/`date_end`) separate from this.

`ExtractConfig` (`extract:`) configures zip extraction and is a plain
`BaseModel`: file-only on purpose, no env prefix and no CLI flag.
`flatten_single_root` (default true) lifts a single wrapper folder's contents
to the TDoc folder root; `exclude` (default `.git/`, `.hg/`, `.svn/`) adds
gitignore-style skip patterns on top of `utils/clutter.py`.

## CacheManager (Runtime Paths)

Single source of truth for all file paths. Register once at program start, then resolve everywhere.

```python
from tdoc_crawler.config import resolve_cache_manager

manager = resolve_cache_manager()
manager.root  # cache root directory
manager.db_file  # SQLite database
manager.http_cache_file  # HTTP cache
manager.checkout_dir  # checkout root (TDoc and spec checkouts)
```

## Key Rules

- **Never hardcode paths** like `~/.3gpp-crawler`. Always use `CacheManager`.
- **No defensive fallbacks** around `resolve_cache_manager()`. If it's not registered, that's a dev error — let it fail.
- The CLI registers `CacheManager` at startup. Library users must register their own.

## Common Mistakes

```python
# ❌ WRONG
Path.home() / ".3gpp-crawler"
try:
    manager = resolve_cache_manager()
except CacheManagerNotRegisteredError:
    manager = CacheManager(default_cache_dir).register()

# ✅ CORRECT
manager = resolve_cache_manager()
```

## CLI Config Commands

`config` is mounted on the `3gpp-crawler` entry point (`cli/mgmt_app.py`), not on `tdoc-crawler`.

```bash
3gpp-crawler config init 3gpp-crawler.toml
3gpp-crawler config show
```
