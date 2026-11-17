# tdoc_crawler — Core Library

Domain-oriented architecture for crawling and querying 3GPP TDoc, Spec, and Meeting data.

## Import Patterns

```python
# TDoc operations (explicit submodule imports)
from tdoc_crawler.tdocs.operations import TDocCrawler
from tdoc_crawler.tdocs.operations.fetch import fetch_missing_tdocs
from tdoc_crawler.tdocs.sources.whatthespec import resolve_via_whatthespec
from tdoc_crawler.database.oxyde_models import TDocMetadata

# Meeting operations
from tdoc_crawler.meetings.operations import MeetingCrawler

# Spec operations
from tdoc_crawler.database import SpecDatabase
from tdoc_crawler.specs.operations.checkout import checkout_specs
```

**Note:** Domain packages do not re-export operations to avoid circular imports.

## HTTP Caching (MANDATORY)

All HTTP requests **MUST** use `create_cached_session()`:

```python
from tdoc_crawler.http_client import create_cached_session

with create_cached_session() as session:
    response = session.get(url)
```

The hishel SQLite cache is bounded by `http.cache_max_bytes` (default 2 GiB, `0` = unlimited) passed as `max_size` to `SqliteStorage`; expired rows and eviction are otherwise only reclaimed lazily and SQLite never shrinks the file. `3gpp-crawler cache prune` (core: `http_client/cache_maintenance.py::prune_http_cache`) removes expired rows, evicts to a size bound, and VACUUMs. Call it for an oversized `http-cache-v2.sqlite3`.

## HTTP/3 MustDowngradeError (CRITICAL)

`www.3gpp.org` and `portal.3gpp.org` advertise HTTP/3 via `Alt-Svc` header but cannot handle it. This triggers `MustDowngradeError` from `urllib3-future` (bundled with niquests), wasting ~10 seconds per request in retries.

**Two fixes required:**

### 1. `niquests.Session(disable_http3=True)` — for raw sessions

Applies to ALL naked `Session()` calls outside `create_cached_session()`:

```python
# CORRECT
session = requests.Session(disable_http3=True)
with requests.Session(disable_http3=True) as session:
    ...

# WRONG — will crash with MustDowngradeError
session = requests.Session()
```

| Location | Fixed? |
|----------|--------|
| `meetings/sources/portal.py` | ✅ |
| `tdocs/operations/checkout.py` (3 locations) | ✅ |

### 2. `_NiquetsCacheAdapter` — for hishel cached sessions

`create_cached_session()` mounts a `_NiquetsCacheAdapter` (niquests `HTTPAdapter` subclass running hishel's RFC 9111 state machine). On cache misses it calls its own niquests `HTTPAdapter.send()` → `urllib3` transport. Since niquests installs `urllib3-future` (which supports HTTP/3), `disable_http3=True` on the `Session` alone is not enough — the adapter would create its own connection pool.

The fix: the adapter passes `disable_http3=True` to `super().__init__()`; niquests adds `HttpVersion.h3` to the pool's `disabled_svn` itself, so no `init_poolmanager()` override is needed (and none exists — do not reintroduce one).

**Enforcement:** If you ever create a raw `niquests.Session()` or `requests.Session()` (aliased from niquests), add `disable_http3=True` without exception. If you create a custom adapter mounted on a cached session, pass `disable_http3=True` through to its `HTTPAdapter.__init__`.

## Multiprocessing Spawn Deadlock Under MCP (CRITICAL)

The stdio MCP server (`mcp_server.py`) runs with stdin/stdout in overlapped
(async I/O) mode on Windows. `ProcessPoolExecutor` spawn children inherit
those handles and deadlock on synchronous I/O — symptoms: crawl hangs forever,
no errors. `TDocCrawlConfig.executor` lets callers pick in-process parallelism
(`"threading"`, or `"subinterpreter"` on Python 3.14+); the MCP wrapper picks
it automatically. Never use multiprocessing executors from MCP tool code.

## Anti-Duplication (DRY)

Search before implementing. Check relevant domain package (`tdocs/`, `meetings/`, `specs/`). Refactor rather than duplicate.

**Logic Placement:**

| Logic Type | Location |
|------------|----------|
| Domain logic | `<domain>/` |
| Parsing logic | `parsers/` |
| API clients | `clients/` |
| Shared utilities | `utils/` |

## TDoc Data Sources

| Source | Module | Auth | Batch | Single | Use Case |
|--------|--------|:----:|:-----:|:------:|----------|
| Excel DocList | `tdocs/sources/doclist.py` | No | ✓ | ✗ | Batch crawl |
| WhatTheSpec API | `tdocs/sources/whatthespec.py` | No | ✗ | ✓ | Single lookups |
| 3GPP Portal | `tdocs/sources/portal.py` | Yes | ✗ | ✓ | Authenticated fallback |
| DynaReport WI lists | `workitems/sources/dynareport.py` | No | ✓ | ✓ | Work item catalogue |

Work items come from the public DynaReport pages: the per-lead-body lists(`TSG-WG--<WG>--wis.htm`) are the current catalogue source (crawl), and
`WorkItemDetails.aspx?workitemId=<UID>` plus `WiSpec--`/`WiCr--<UID>.htm`
enrich status, parent/child and outputs per work item. The global `WI-List`
page lags for in-flight work items — discovery and audit only. The portal
grid pages (`WorkItems.aspx`, `Specifications.aspx`, `ChangeRequests.aspx`)
are not scraped (Telerik postbacks, login). TDoc→work-item links come from
the document list `Related WIs` column.

## By-ID Fetching (checkout / open)

`fetch_missing_tdocs()` resolves TDocs the query did not return, in order:
(1) public portal URL endpoint (`PortalClient.extract_tdoc_url()`) when
`url_only_first=True` — checkout/open pass it, query does not; URL-only records
have empty bibliographic fields, (2) credentialed portal metadata when available,
(3) WhatTheSpec (no credentials, or portal credential/network failure).

Two invariants keep by-ID records from becoming orphans:

- `ensure_meeting_links()` loads the subgroup's meetings once from the public
  portal API when the local DB has none for that subgroup. `fetch_meetings()`
  is synchronous and unauthenticated — do not wrap it in a cached session.
- `TDocDatabase.upsert_tdoc()` / `bulk_upsert_tdocs()` call
  `_resolve_meeting_from_url()`, which maps the TDoc URL to a meeting through
  `MeetingDatabase.find_meeting_id_for_url()` (longest `files_url` prefix).
  `_resolve_tbid()` then derives the parent working group.

`tdoc crawl --meeting/-m` filters by meeting short name (`SA4#138`),
normalized name (`S4-138`), fnmatch pattern, or meeting ID — a leading `3GPP`
on either side is ignored. It raises `MeetingPatternError` (CLI exit 1) for
a pattern that matches nothing, with up to 10 known short names as hints.

`tdoc crawl` retries a meeting whose document list fails (`max_retries`,
default 3, capped backoff) and retries only the still-failed meetings; a
meeting that keeps failing is reported in the final error list, and any
non-empty error list exits 1 — never exit 0 with silently dropped meetings.

`tdoc checkout` exits 1 after listing every failed TDoc. A `withdrawn`
result is a skip, not a failure: it increments `CheckoutResult.skipped_count`
and is reported as `Skipped: N withdrawn`. Zip members whose directory name
has trailing spaces/dots are sanitized to the on-disk spelling before the
zip-slip check. `--workers/-j` (core `checkout_tdocs(..., workers=...)`) runs
downloads in a `ThreadPoolExecutor` with per-download sessions, merged in input
order; a 0-byte or zero-member archive fails (`ValueError`), and 0-byte responses
retry the corrected URL. `_resolve_corrected_url()` matches directory listings
loosely (case/whitespace/encoding ignored) for names like `S4-250486 .zip`.

WhatTheSpec records for TDocs without a document carry `link: ""`. Both
`checkout_tdoc()` and `_resolve_archive()` reject an empty `metadata.url`
with `no download URL` *before* creating directories (the checkout path mirrors
the URL); `download_to_file()` also validates the URL scheme first.

`tdoc refresh` re-reads document lists for meetings started within
`crawl.refresh_lookback_days` (default 14, concluded meetings included) with
`incremental=False`. Core `tdocs/operations/refresh.py::refresh_tdocs()` snapshots
before/after and reports field-level changes per meeting, and persists corrected
URLs found by `_resolve_corrected_url()`; its change report excludes local
bookkeeping fields (`date_updated`, `date_retrieved`, validated flags, file size).

## Agenda Hierarchy

Document lists carry only the leaf agenda item a document was filed under.
Parent items (e.g. `4 ULBC-MED` above `4.5 Qualification/Selection rules`)
appear in no portal or FTP document list, so agenda text matching needs them.

- **Source of truth: the meeting's own agenda document** — the document-list row
  with `Type == "agenda"`. It is downloaded from the FTP as a TDoc zip and
  parsed from the DOCX (`utils/office.py`, stdlib only).
- `tdocs/sources/agenda.py` selects the agenda document, parses it
  (`utils/agenda.py`) and validates it against the document list
  (`agenda_matches_document_list`). An agenda document whose item titles
  contradict the document list belongs to another meeting and is rejected.
- **Never use the meeting folder's `Agenda/agenda.csv`**: one FTP folder serves
  many meetings, and that file belongs to the newest of them.
- Only missing parents trigger a download; parents already present in the
  document list are reused as-is.
- Parents are stored per meeting in `MeetingAgendaItem`; agenda filters
  (`--agenda` / `--agenda-ex`, MCP `agenda`) match leaf **and** ancestor text.

## Type Design

Never annotate structured data as `dict[str, Any]` or `dict[str, object]`. Pick
the narrowest shape that fits:

| Data | Shape | Where |
|------|-------|-------|
| JSON-shaped values (config files, portal payloads, stored metadata) | `JSONValue` / `JSONObject`, `coerce_json_value()` at the boundary | `utils/json_types.py` |
| Config file contents | `ConfigValue` / `ConfigSection` / `ConfigDocument` | `config/sources.py` |
| Internal records with known fields | `dataclass` | domain `models.py` (e.g. `SpecMetadata` in `specs/models.py`) |
| Records that must stay dict-shaped | `TypedDict` | `models/statistics.py`, `workitems/models.py` |
| Untrusted input | Pydantic model (validation at the boundary) | domain `models.py` |

- `JSONValue` is covariant (`Sequence`/`Mapping`), so `dict[str, str]` is a
  valid JSON value without casts. `ConfigValue` follows the same pattern.
- `TypedDict` is **not** assignable to `Mapping[str, JSONValue]` — convert
  explicitly (`statistics_to_dict()` in `cli/printing.py`).
- Pydantic rejects `None` for `Lax*` fields: drop `None` before
  `TDocMetadata(**data)`.
- `Any` survives only for genuinely dynamic signatures (third-party
  `**kwargs`, Typer's `__call__` override) — document why at the call site.

## Database

SQLite via Oxyde ORM (see `database/AGENTS.md`). TDoc IDs use `.upper()` for case-insensitive comparison.

## Circular Import Prevention

Refactor to eliminate circular dependencies. Extract shared types to `models/` layer — both modules import from neutral `models/`.

Constraints in force: `tdocs/operations/checkout.py` must not import anything that imports it back. `mcp_server` must never import `tdoc_app`, which is why `tdoc checkout` lives in `cli/checkout.py`. Inline imports are forbidden (pyreorder hoists them) — resolve cycles by moving code, not by deferring imports.

## TDoc Checkout Layout

`tdoc open` (`prepare_tdoc_file`) and `tdoc checkout` (`checkout_tdocs` in `cli/checkout.py`) MUST share one business-logic path: both compute the on-disk location via `get_checkout_path()` (mirrors the 3GPP server URL: `checkout_dir/<tsg>/<wg>/<meeting>/Docs/<tdoc_id>`). Never introduce a parallel layout.

The main file inside an extracted zip is resolved by `resolve_main_file()` in
`tdocs/operations/main_file.py`, via `prepare_tdoc_selection()` (used by
`prepare_tdoc_file()`/`tdoc open`). Precedence: manual override (`MainFileOverride`,
`tdoc main-file`) > stored classification whose member still exists (reused with
its original source/confidence, no model call) > single eligible file (heuristic,
regardless of global selector) > decision model (`checkout.selector=decision_model`,
TypeSafe System One) > heuristic. `tdoc open --selector` overrides the strategy
for one run. `open`, MCP `get_tdoc_main_file`, and `resolve_tdoc_main_file()` share
that orchestration; `TDocDatabase.get_main_file_state()` is the single
override+record lookup used by `open` and `main-file show`. A reused record keeps
its provenance (no rewrite); a stale member falls back and replaces the record.
`reclassify_tdocs()` replays classification for checked-out TDocs and skips manual
choices unless forced. `selector = manual` raises `FileNotFoundError` without an
override or reusable record. The heuristic (`select_heuristic_main_file`, optional
`title` enables difflib fuzzy match) ranks: exact `<tdoc_id>.<ext>` > title
similarity (0.6) > ID prefix (case-insensitive) > revision marks (`.docx` content
probe) > `DocumentType` order (`models/base.py`: `.docx > .pptx > .ppt > .pdf >
.xlsx > .doc > .xls`; subjective) > mtime, then name. Fallbacks: largest
document-suffix file, then largest non-clutter file. `_select_main_file()` is a
compat wrapper running only the heuristic.

Clutter filtering: gitignore-style patterns from `utils/clutter.py`. Defaults ship as packaged data (`utils/clutter-ignore`), copied to `<cache-dir>/clutter-ignore` for user editing (`!` negation re-includes; deleting the file restores defaults). The filter runs at zip extraction (`safe_extract_zip`), because sidecars inherit the original's suffix and suffix-based consumers cannot tell them apart, and in the main-file selector (covers checkout dirs with legacy clutter on disk).

Extraction options come from `[extract]` (`ExtractConfig`: `flatten_single_root`, `exclude`) and reach `safe_extract_zip()` through `checkout_tdoc(..., extract=...)`. File-only config: `ExtractConfig` is a plain `BaseModel`, deliberately without `BaseSettings`/env prefix, and no CLI flag exists. Flattening only triggers when every non-directory member sits under one top-level folder (a root-level file disables it); `exclude` layers on top of clutter-ignore and excluded members are never written, not deleted afterwards.

## Archive Member Tracking

Zip member listings are stored in the `ArchiveMember` table (`database/archives.py`, `utils/archive.py`), keyed `kind:item_id:member_path` (`kind` = `tdoc` | `spec`). Rows are written only on checkout (local zip listing) and on explicit `tdoc files` / `spec files` / `list_*_files` requests (remote HTTP range listing via `unzip_http.RemoteZipFile`). Nothing is crawled eagerly.

- `tdoc checkout` deletes the TDoc zip after extraction unless `--keep-zip` (MCP `keep_zip`). Spec zips are always kept under the spec target dir.
- The remote listing uses `unzip_http`'s own urllib3 pool, NOT `create_cached_session()`. Exception to the HTTP caching rule, inherited from the spec doc-only path; the listing is cached in the DB instead.
- `--refresh` (MCP `refresh`) re-reads the remote listing and replaces stored rows.

## Testing

See `tests/AGENTS.md`.
