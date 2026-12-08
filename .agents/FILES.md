# AGENTS.md — FILES

Single source of truth for paths, config keys, and naming conventions.
Kept compact — agents hallucinate less when they know where definitions live.

## Pattern

- One file owns each class of definition (paths, config defaults, enums).
- Import from that file. Never hard-code values in other modules.
- Variables that address files get `_file` suffix; directories get `_dir`.

## Project-specific sources of truth

| What | Where | Key names |
|------|-------|-----------|
| Runtime paths | `src/tdoc_crawler/config/cache_manager.py` | `CacheManager`, `resolve_cache_manager()`, `DEFAULT_*` constants |
| Config settings | `src/tdoc_crawler/config/settings.py` | `ThreeGPPConfig` (alias `TDocCrawlerConfig`), `PathConfig`, `HttpConfig`, `CredentialsConfig`, `CrawlConfig` |
| Config hierarchy | `src/tdoc_crawler/config/hierarchy.py` | `PROJECT_DIR_NAME`, `PROJECT_FILES`, `build_hierarchy()`, `discover_config_paths()`, `load_config()`, `merge_documents()` |
| Config errors | `src/tdoc_crawler/config/errors.py` | `ConfigLoadError` (re-exported from `config/sources.py`) |
| Config provenance | `src/tdoc_crawler/config/resolution.py` | `ResolvedConfig`, `ConfigFileProblem`, `resolve_config()`; backs `config show --sources` and `config doctor` |
| Config export | `src/tdoc_crawler/config/export.py` | `ConfigExporter`, `ConfigField`, `CONFIG_FILE_SUFFIX`; the only config writer (TOML) |
| Env vars | `.env.example` | `TDC_*`, `HTTP_CACHE_*`, `TDC_EOL_*`, `TDC_CRAWL_*` |
| Domain constants | `src/tdoc_crawler/constants/` | `patterns.py` (regexes), `urls.py` |
| Domain enums | `src/tdoc_crawler/models/base.py` | StrEnum: `TDocStatus`, `SourceKind`, `TagKind`, `OutputFormat`, `SortOrder` |
| DB models | `src/tdoc_crawler/database/oxyde_models.py` | Oxyde models, one per table |
| HTTP session | `src/tdoc_crawler/http_client/session.py` | `create_cached_session()`, `download_to_file()`, `PoolConfig` |
| Docs config | `zensical.toml` (default builder; `mise run docs`) + `mkdocs.yml` (GitHub Pages workflow; `mise run docs:mkdocs`) | nav, theme, plugins - update BOTH navs when adding/removing pages |
| Docs images | `docs/images/` | `banner.jpg` (README header), `banner-docs.jpg` (docs landing page) - banners are 3:1, 2000px wide JPEG. `logo.jpg` is the source mark, not embedded in any page |
| Mise tasks/tools | `.config/mise/config.toml` + `conf.d/*.toml` | task definitions split by category; dev-feature tools/MCP/skills driven by `data/dev-features.csv` + `data/skills.csv` via `scripts/install_dev_features.py` (`mise run add-mcp-servers`, `mise run add-skills`) |
| CI / release / docs / mirror | `.github/workflows/release.yml` (CalVer tag, GitHub release with LLM-drafted notes from `scripts/release_notes.py` falling back to `--generate-notes`, PyPI trusted publishing on published GitHub releases only with the tag matching the package version, mirror push to forge), `.github/workflows/docs.yml` (GitHub Pages) | Default branch `main` on GitHub; forge is a mirror only |
| CLI commands | `src/tdoc_crawler/cli/` | Typer apps: `tdoc_app`, `spec_app`, `mgmt_app`, `config_app`, `tag_app`, `mcp_app` |
| Credentials | `src/tdoc_crawler/credentials.py` | `set_credentials()`, EOL auth |

## Naming conventions

- **Archived plans** (`.agents/history/`, version-controlled):
  `YYYY-MM-DD_<TYPE>_<summary>.md` — date = **completion date** of the
  work, `TYPE` ∈ `SUMMARY` | `ANALYSIS` | `PLAN`. Example:
  `2026-08-10_SUMMARY_feature1.md`.
- **Active plans** (`.agents/plans/`, gitignored): no date prefix, but the
  plan **must embed a date** (creation timestamp) in its content — e.g.
  `Created: YYYY-MM-DD` line or a front-matter `date:` field. Filename
  stays descriptive (`01-sub-feature.md`), order = implementation order.

## Subdirectory

If this file grows past its size budget, split detail into
`.agents/files/<name>.md` — every file there MUST be listed above.
