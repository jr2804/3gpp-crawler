# CLI Submodule

CLI-only code conventions for the `tdoc_crawler` CLI.

## Design Principle

`cli/` contains **only CLI-related functionality**. The core `tdoc_crawler` package is a standalone library.

**STRICT RULE: NEVER duplicate core library logic in CLI.** If functionality belongs in the core, move it there and have CLI import it.

## Classification

### CLI Code (belongs in `cli/`)

- Typer command definitions (`@app.command()`)
- Typer argument/option types (`Annotated[...]`)
- Rich console output and formatting
- CLI-specific input parsing

### Library Code (belongs in core)

- Data models and schemas
- Database operations
- HTTP fetching and caching
- Data normalization/transformation

**Rule of thumb:** If useful to a Python developer using `tdoc_crawler` as a library, it belongs in the core.

## Module Responsibilities

| Module | Responsibility |
|--------|----------------|
| `mgmt_app.py` | `3gpp-crawler` entry point; mounts `tdoc`, `spec`, `meetings`, `work-items`, `config`, `tag`, `database`, `cache`, `mcp` |
| `tdoc_app.py` | `tdoc-crawler` entry point: crawl, refresh, query, open, stats, checkout; mounts `main-file` |
| `main_file_app.py` | `tdoc main-file` group: `set`, `clear`, `show`, `list`, `reclassify` — manual overrides plus bulk re-classification of checked-out TDocs (`tdocs/operations/reclassify.py`); `print_main_file_state()` / `MAIN_FILE_TABLE_COLUMNS` are the shared row builder reused by `tdoc open` — never duplicate the show row in another command |
| `spec_app.py` | `spec-crawler` entry point: crawl, query, checkout, open |
| `config_app.py` | `config init` (TOML only), `show` (+`--sources` provenance), `doctor` (searched locations / per-file parse problems, `--json`), `validate` (TOML only), `docs` |
| `tag_app.py` | `tag add`, `remove`, `list` |
| `database_app.py` | `database` (alias `db`): `clear-tdocs`, `clear-specs`, `clear-meetings`, `clear-all`, `export-tags`, `import-tags`; owns all destructive DB operations. Clears touch database rows only — `--purge-checkouts` is the sole opt-in that deletes downloaded files |
| `cache_app.py` | `cache` group: `prune` — deletes expired HTTP-cache rows, evicts to `http.cache_max_bytes`, and VACUUMs the SQLite file. Owns HTTP-cache maintenance CLI; core logic in `http_client/cache_maintenance.py` |
| `mcp_app.py` | `mcp` command (Model Context Protocol server) |
| `workitems_app.py` | `3gpp-crawler work-items` group: `crawl` + `enrich` (DynaReport lists / portal pages) and `query` + `audit` (catalogue) |
| `meetings_app.py` | `3gpp-crawler meetings` group: `crawl` (meeting metadata) and `query` (meeting database) |
| `checkout.py` | `tdoc checkout` command; standalone so `mcp_server` can import it without cycling through `tdoc_app` |
| `specs.py` | `spec checkout` and `spec open` commands |
| `crawl/`, `query/` | Command implementations for the crawl and query subcommands |
| `crawl/refresh.py` | `tdoc refresh`: `--days` (lookback, default `crawl.refresh_lookback_days`), `--no-repair-urls`, `--output`, `--workers`; prints a per-meeting change table. Core logic in `tdocs/operations/refresh.py` |
| `args.py` | Typer `Annotated` option and argument types |
| `_shared.py` | Shared Typer helpers (`GlobSafeTyper`, `parse_scope` for `--working-group`/`--sub-group`) |
| `utils.py`, `formatting.py`, `printing.py` | CLI helpers, output formatting, Rich tables |
| `constants.py`, `config.py` | CLI constants; `load_cli_config` |

`--working-group` is RAN/SA/CT only; sub-working group codes (`SA4`, `S4`, `R1`)
belong in `--sub-group`, and `parse_scope()` enforces that split. Exceptions:
`query/specs.py` filters on the stored sub-WG string via
`parse_spec_working_group()` (so `spec query -w SA4` works).

`tdoc crawl --meeting/-m` (`MeetingPatternOption` in `args.py`) narrows the
meetings to crawl. The patterns are matched in the CLI against meetings already
in the database, so an unmatched pattern exits 1 with
`MeetingPatternError` — never silently crawl everything.

All crawl and checkout commands exit 1 when per-item errors remain (every
error is printed, never truncated); withdrawn TDocs count as skipped, not
failed. `work-items enrich` follows the same rule via `summary.failed`.
`tdoc checkout --workers/-j` (>1) downloads in parallel via per-TDoc sessions
and records results in input order; the CLI owns only the option and progress
reporting — the parallel loop lives in core `checkout_tdocs(..., workers=...)`.
`tdoc refresh` is a data-output command: it must accept `--output` and print
per-meeting changes. It is exposed on both `tdoc-crawler` and
`3gpp-crawler tdoc` (via `mgmt_app.py`).

## Import Direction

- CLI (`cli/`) → Core (`tdoc_crawler/`)
- Core submodules → Common layer (`models/`)
- **Never:** Core importing from CLI

## CRITICAL: Multi-Value CLI Options Must Use StrEnum

CLI options accepting two or more fixed string values **MUST** be backed by `StrEnum` classes — never bare `str` with manual validation.

```python
# CORRECT — the enum is the single source of truth
class Mode(StrEnum):
    FAST = "fast"
    FULL = "full"

ModeOption = Annotated[
    Mode,
    typer.Option("--mode", ...),
]

# WRONG — bare str with manual if/else validation
ModeOption = Annotated[str, typer.Option("--mode", ...)]
if mode not in ("fast", "full"):  # ← NEVER do this
```

**Why:** Typer validates enum values automatically. No manual string checks, no typos, no forgotten cases.

**Where to define:** Domain-agnostic enums go in `models/base.py`; the logging level enum `LogLevel` lives in `logging/__init__.py` next to `set_verbosity()`. Domain enums stay in their domain module (e.g. `tdocs/models.py`, `models/working_groups.py`). Find current ones with `grep -rn "(StrEnum)" src/`.

## CRITICAL: Every Data Output Command Has `--output`

Any command that prints data or results (tables, lists, summaries, dumps) MUST accept `--output` / `-o` typed `OutputFormat` (`OutputFormatOption` in `args.py`, default `OutputFormat.TABLE`) and route through `print_structured_output()` / `format_output()` from `cli/formatting.py`. Machine formats must stay clean: no progress bars or status prose on stdout.

Exceptions (text-only by design): `version`, `config init` (writes a file; its target path is a positional argument), `config show` (emits TOML because config is TOML-only; `--sources` adds provenance), `config docs`, and `crawl tdocs` / `meetings crawl` (progress and status only). `open` launches a file but also prints the stored classification via the shared `print_main_file_state()`, so it accepts `--output` for that row.
