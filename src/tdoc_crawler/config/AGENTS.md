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

**Config discovery** (lowest to highest precedence; implemented as a façade
over `config/hierarchy.py` in `config/sources.py`):

1. System — `/etc/3gpp-crawler/` (`conf.d/*`, then `config.toml`)
2. User — `$XDG_CONFIG_HOME/3gpp-crawler/` (falls back to `~/.config`)
3. Project directory — `.config/3gpp-crawler/` in CWD and every parent,
   nearest last
4. Project files — `.config/3gpp-crawler.toml`, `.3gpp-crawler/config.toml`,
   `3gpp-crawler.toml`, `.3gpp-crawler.toml`, `3gpp-crawler.local.toml`,
   `.3gpp-crawler.local.toml` (highest)

Hidden variants outrank their shared file, `.local` variants outrank non-local,
and `conf.d` fragments rank below their scope's directory entry. TOML is the
only format: every discovered file, every `conf.d` drop-in, `--config <file>`
and `config validate --file` all require `.toml`, and a non-TOML file is
rejected with an error naming the format. Parent-directory search is active, so
an ancestor `3gpp-crawler.toml` applies. `docs/config.md` owns the full ordered
location table.

**config-hierarchy adapter:** `config/hierarchy.py` owns discovery, parsing,
interpolation and merging — `PROJECT_DIR_NAME`, `PROJECT_FILES` (highest
precedence first), `build_hierarchy()`, `discover_config_paths()`,
`load_config(interpolate=..., strict=...)` and `merge_documents()`.
`sources.py` is a thin façade: it reverses discovery to lowest-first and
delegates parsing and merging to the library (value-level `${VAR}`
interpolation, unset left literal). `ConfigLoadError` lives in
`config/errors.py` and is re-exported from `sources.py`. `config/export.py`
owns the only writer (`ConfigExporter`, TOML); `None` values are omitted
because TOML has no null. Do not add a second discovery/merge implementation,
do not reintroduce YAML/JSON parsing, and do not reintroduce the removed
`.config/.3gpp-crawler` locations or any other compatibility shim. The
dependency is PyPI `config-hierarchy>=2026.12.4` (wheels; no Rust toolchain
needed).

**Provenance:** `config/resolution.py` builds the merged document while
retaining the library's `Setting` provenance and `Location` list.
`ThreeGPPConfig.resolve(...)` returns `ResolvedConfig` (`config`, `settings`,
`locations`, `used_files`, `problems`) and backs `config show --sources` and
`config doctor`. Unlike `from_settings()`, it collects per-file parse failures
instead of aborting on the first one. Keep `from_settings()` as the plain-model
entry point for library callers.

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
3gpp-crawler config show --sources   # key, value, winning file, overridden values
3gpp-crawler config doctor [--json]  # searched locations, used files, parse problems
3gpp-crawler config validate --file config.toml  # TOML only
```
