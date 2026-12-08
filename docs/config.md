# Configuration Guide

This guide covers the configuration system for 3gpp-crawler, including config file discovery, validation, and migration from environment variables.

## Overview

The 3gpp-crawler uses a composable configuration system with two complementary parts:

1. **ThreeGPPConfig** (pydantic-settings) — Type-safe configuration from files/env vars (also available as `TDocCrawlerConfig` alias)
1. **CacheManager** (runtime paths) — File system path resolution

Configuration can be provided via:

- Config files (TOML only, discovered automatically)
- Environment variables
- CLI arguments

### Config File Discovery

Configuration is layered across four scopes: **system**, **user**,
**project directory**, and **project file**. The layers are applied from lowest
to highest precedence, so later entries override earlier ones:

| # | Location | Scope |
|---|----------|-------|
| 1 | `/etc/3gpp-crawler/conf.d/*` (alphabetically) | system |
| 2 | `/etc/3gpp-crawler/config.toml` | system |
| 3 | `$XDG_CONFIG_HOME/3gpp-crawler/conf.d/*` | user |
| 4 | `$XDG_CONFIG_HOME/3gpp-crawler/config.toml` | user |
| 5 | `<parent>/.config/3gpp-crawler/conf.d/*` | project |
| 6 | `<parent>/.config/3gpp-crawler/config.toml` | project |
| 7 | …the same two entries for every parent directory, root first | project |
| 8 | `.config/3gpp-crawler/conf.d/*` | project |
| 9 | `.config/3gpp-crawler/config.toml` | project |
| 10 | `.config/3gpp-crawler.toml` | project |
| 11 | `.3gpp-crawler/config.toml` | project |
| 12 | `3gpp-crawler.toml` | project |
| 13 | `.3gpp-crawler.toml` | project |
| 14 | `3gpp-crawler.local.toml` | project |
| 15 | `.3gpp-crawler.local.toml` (highest project precedence) | project |

`$XDG_CONFIG_HOME` falls back to `~/.config`. **Parent directories are
searched**, so a `3gpp-crawler.toml` in a repository's parent (or in `~`)
applies even if you forgot it exists. Nearer parents win over farther ones.

Every discovered file is `.toml`, including `conf.d` fragments (merged
alphabetically inside their scope). That is also the only format accepted by
`--config <file>` and `config validate --file`: a `.yaml`, `.yml` or `.json`
file is rejected with an error naming the format. An explicit `--config`
overrides the discovered files entirely.

Ordering within a scope is deliberate:

- A hidden variant (`.3gpp-crawler.toml`) outranks its shared file
  (`3gpp-crawler.toml`).
- A local variant (`*.local.toml`) outranks the non-local file of the same
  name.
- `conf.d` fragments rank *below* the directory entry of their scope.
- Named project files outrank `.config/3gpp-crawler/config.toml`, so
  `3gpp-crawler.toml` in the repository root is the highest shared project
  file (only the hidden and local variants above it win).

**Precedence:** CLI args > Config file > Environment variables > Defaults

#### Variable interpolation

String values may reference environment variables:

```toml
[checkout]
systemone_api_key = "${TYPESAFE_API_KEY}"
systemone_base_url = "${TYPESAFE_BASE_URL:-https://api.typesafe.ai}"
```

- `${VAR}` is replaced by the variable's value.
- `${VAR:-default}` uses `default` when `VAR` is unset or empty.
- `$${VAR}` is a literal `${VAR}`.
- An unresolved `${VAR}` without a default is left as-is (validation may then
  reject it).

Interpolation happens on **values**, not on the raw file text: a placeholder
must be inside a quoted TOML string. The interpolated value is always
a string; pydantic coerces it to the field's type (for example an `int`).

#### Inspecting discovery

```bash
# Where did each effective setting come from?
3gpp-crawler config show --sources

# Which locations were searched, which files were used, and what failed to parse?
3gpp-crawler config doctor
3gpp-crawler config doctor --json
```

`config doctor` exits 1 when any discovered file cannot be read or parsed, so it
is suitable for CI checks.

### Global Configuration

Put settings that should apply to every project in
`~/.config/3gpp-crawler/config.toml`. This is the recommended place for
credentials and the decision-model setup, so they are not committed to a
repository or repeated in shell environment variables:

```toml
[checkout]
selector = "decision_model"
systemone_api_key = "your-typesafe-key"
# systemone_base_url = "https://api.typesafe.ai"
# systemone_model = "jev-latest"
# systemone_min_confidence = 0.7
```

Project files override the global file; `TDC_CHECKOUT_*` environment
variables are the next fallback.

## Configuration Options

### Path Settings

File system paths for cache, database, and checkout

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `cache_dir` | Path | ~/.3gpp-crawler | Root cache directory for storing downloaded files and metadata |

Database and checkout paths are derived by `CacheManager` from `cache_dir`
(`3gpp_crawler.db`, `checkout/`); they are not configurable fields.

### HTTP Settings

HTTP client behavior, caching, timeouts, and retries

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `cache_ttl` | int | 7200 | Time-to-live for HTTP cache entries in seconds |
| `cache_enabled` | bool | true | Enable HTTP response caching |
| `verify_ssl` | bool | true | Verify SSL certificates for HTTPS requests |
| `max_retries` | int | 3 | Maximum number of retry attempts for failed requests |
| `timeout` | int | 30 | HTTP request timeout in seconds |

### Credentials Settings

ETSI Online (EOL) portal authentication credentials

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `username` | str | (none) | Username for ETSI Online (EOL) portal authentication |
| `password` | str | (none) | Password for ETSI Online (EOL) portal authentication |
| `prompt` | str | (none) | Custom prompt message for interactive credential entry |

### Crawl Settings

Crawling filters, limits, and worker configuration

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `working_group` | str | (none) | Default working group filter (`RAN`, `SA`, `CT`). Sub-working-group codes such as `S4`/`RAN1` belong in `sub_group`. |
| `sub_group` | str | (none) | Default sub-working-group filter (e.g. `S4`, `RAN1`, `CT3`) |
| `date_start` | str | (none) | Start date filter (YYYY-MM-DD, YYYY-MM, or YYYY format) |
| `date_end` | str | (none) | End date filter (YYYY-MM-DD, YYYY-MM, or YYYY format) |
| `source_like` | str | (none) | SQL LIKE pattern to match document source |
| `agenda_like` | str | (none) | SQL LIKE pattern to match agenda item |
| `title_like` | str | (none) | SQL LIKE pattern to match document title |
| `limit` | int | 1000 | Maximum number of documents to crawl |
| `workers` | int | 4 | Number of concurrent workers for crawling |

### Checkout Settings

Main-document selection for TDoc archives (`TDC_CHECKOUT_*` env prefix)

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `selector` | str | "heuristic" | Strategy: `heuristic`, `decision_model`, or `manual` (stored overrides only; open fails without one) |
| `max_model_candidates` | int | 20 | Maximum archive members sent to the decision model as choices |
| `systemone_base_url` | str | "<https://api.typesafe.ai>" | Base URL of the TypeSafe System One API |
| `systemone_api_key` | str | (none) | TypeSafe API key (`TDC_CHECKOUT_SYSTEMONE_API_KEY` or `TYPESAFE_API_KEY`) |
| `systemone_model` | str | "jev-latest" | System One model alias for main-file decisions |
| `systemone_min_confidence` | float | 0.7 | Minimum model confidence accepted before falling back to the heuristic |
| `systemone_timeout` | float | 30.0 | Timeout in seconds for System One requests |

Selection runs inside `tdoc open`, `tdoc main-file reclassify`, the MCP
tools `get_tdoc_main_file` / `reclassify_main_files`, and the library's
`resolve_tdoc_main_file()` / `reclassify_tdocs()`; `tdoc checkout` just
downloads and extracts. Override the configured selector for one run with
`tdoc open <TDOC> --selector decision_model` or
`tdoc main-file reclassify --all --selector decision_model`.

Every automatic selection is remembered in the database (member path,
source, selector, confidence). `tdoc open` reuses a stored classification when
its member path still exists in the archive and prints the same row as
`tdoc main-file show`, which also displays it. That stored record is what
`tdoc main-file reclassify` replays in bulk; manual choices are skipped
unless `--include-manual --confirm-overwrite` is passed. An archive with one
eligible file is classified as `heuristic` even when the global selector is
`decision_model` or `manual`; an explicit per-TDoc manual override still wins.

### Extract Settings

Zip extraction of TDoc archives. This section is file-only — it has no
environment variable and no CLI flag, so it must be set in a config file.

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `flatten_single_root` | bool | true | When an archive wraps everything in one top-level folder (e.g. `S4-262108/S4-262108.docx`), extract its contents into the TDoc folder root |
| `exclude` | list[str] | [".git/", ".hg/", ".svn/"] | gitignore-style patterns skipped during extraction (added on top of `clutter-ignore`) |

```toml
[extract]
flatten_single_root = true
exclude = [".git/", ".hg/", ".svn/", "node_modules/", "*.log"]
```

Excluded members are never written to disk — nothing is extracted and then
deleted. The built-in
[clutter rules](https://github.com/jr2804/3gpp-crawler) (`__MACOSX/`, `.DS_Store`,
`Thumbs.db`, `~$*`, …) always apply and can be tuned in the cache
directory's `clutter-ignore` file.

## Config Validate Command

Validate your configuration files to catch errors before running:

```bash
# Validate discovered config
3gpp-crawler config validate

# Validate specific file
3gpp-crawler config validate --file custom.toml

# Treat warnings as errors
3gpp-crawler config validate --strict
```

**Exit codes:**

| Code | Meaning |
|------|---------|
| 0 | All valid |
| 1 | Syntax error (file doesn't parse) |
| 2 | Validation error (bad values) |
| 3 | Warnings only (ok to proceed) |

## Config Docs Command

Show configuration documentation from the command line:

```bash
# Show all sections
3gpp-crawler config docs

# Show specific section
3gpp-crawler config docs --section path
```

**Available sections:** `path`, `http`, `credentials`, `crawl`, `checkout`, `extract`

## Config Init Command

Generate a default configuration file:

```bash
# Generate a TOML config file (TOML is the only supported format)
3gpp-crawler config init 3gpp-crawler.toml

# Force overwrite existing
3gpp-crawler config init 3gpp-crawler.toml --force
```

The path must end in `.toml`; anything else is rejected. Settings without a
value (optional credentials, for example) are omitted rather than written as
`null`, because TOML has no null type — loading the file leaves their defaults
in place.

## Config Show Command

Display the current resolved configuration as TOML:

```bash
# Show the effective configuration as TOML
3gpp-crawler config show

# Show which file supplied each setting
3gpp-crawler config show --sources
```

## Migration from .env

If you have an existing `.env` file, you can migrate to the new config file approach.

### Why Migrate?

- **Single source of truth:** Config files are validated by pydantic, env vars are not
- **Type safety:** Config files get validation errors before runtime
- **Documentation:** Config files can include comments explaining each option
- **IDE support:** Autocomplete and validation in editors

### Migration Steps

1. **Generate a default config file:**

   ```bash
   3gpp-crawler config init 3gpp-crawler.toml
   ```

1. **Copy values from your .env:**

   | .env Variable | Config File Setting |
   |----------------|---------------------|
   | TDC_CACHE_DIR | path.cache_dir |
   | TDC_EOL_USERNAME | credentials.username |
   | TDC_EOL_PASSWORD | credentials.password |
   | TDC_TIMEOUT | http.timeout |
   | TDC_WORKERS | crawl.workers |
   | TDC_VERIFY_SSL | http.verify_ssl |
   | TDC_MAX_RETRIES | http.max_retries |
   | HTTP_CACHE_TTL | http.cache_ttl |
   | TDC_WORKING_GROUP | crawl.working_group |
   | TDC_LIMIT_TDOCS | crawl.limit |

1. **Validate your config:**

   ```bash
   3gpp-crawler config validate
   ```

1. **Remove .env when ready:**

   ```bash
   rm .env  # after confirming config works
   ```

### Config File Precedence

Config files override env vars (later files override earlier, see
[Config File Discovery](#config-file-discovery)):

See the full ordered table under
[Config File Discovery](#config-file-discovery). In short: the user scope and
every parent-directory project scope apply first, then the CWD project
directory, then the named project files.

**CLI args always win** — `--cache-dir` overrides everything.

## Examples

### Minimal Config

Just specify the cache directory:

```toml
[path]
cache_dir = "~/.3gpp-crawler"
```

### Full Config with Credentials

```toml
[path]
cache_dir = "~/.3gpp-crawler"

[http]
timeout = 60
max_retries = 5

[credentials]
username = "your_username"
password = "your_password"

[crawl]
working_group = "SA"
sub_group = "S4"
limit = 500
```

> **Default scope.** `[crawl].working_group` and `[crawl].sub_group` are applied
> as defaults when the matching CLI option (`-w/--working-group`, `-s/--sub-group`)
> is not passed. Explicit CLI scope always takes precedence over the config
> defaults (and over `TDC_WORKING_GROUP` / `TDC_SUB_GROUP` environment
> variables). Passing `-w SA4` on a command is rejected (sub-working-group codes
> belong in `-s`).

### Project-Level Override

Create `.3gpp-crawler.toml` in your project directory to override defaults just for that project:

```toml
[crawl]
workers = 8
limit = 100
```

## Environment Variables

For backward compatibility, environment variables are still supported:

| Variable | Description |
|----------|-------------|
| `TDC_CACHE_DIR` | Cache directory path |
| `TDC_EOL_USERNAME` | ETSI Online username |
| `TDC_EOL_PASSWORD` | ETSI Online password |
| `TDC_TIMEOUT` | HTTP timeout in seconds |
| `TDC_MAX_RETRIES` | Max retry attempts |
| `TDC_VERIFY_SSL` | Verify SSL certificates |
| `HTTP_CACHE_TTL` | HTTP cache TTL in seconds |
| `TDC_WORKING_GROUP` | Default working group filter (`RAN`, `SA`, `CT`) |
| `TDC_SUB_GROUP` | Default sub-working-group filter (e.g. `S4`, `RAN1`) |
| `TDC_LIMIT_TDOCS` | Document crawl limit |
| `TDC_WORKERS` | Number of workers |
| `TDC_CHECKOUT_*` | Main-document selection — see [Checkout Settings](#checkout-settings) (`TDC_CHECKOUT_SELECTOR`, `TDC_CHECKOUT_SYSTEMONE_API_KEY`, …) |

See `.env.example` for the complete list.

______________________________________________________________________

*Field reference: `3gpp-crawler config docs` prints the options for the
installed version; restrict it with `--section path|http|credentials|crawl|checkout`.*
