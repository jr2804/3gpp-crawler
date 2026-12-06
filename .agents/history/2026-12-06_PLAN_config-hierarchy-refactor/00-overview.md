# PLAN: Replace the hand-rolled config management with `config-hierarchy`

Created: 2026-12-06
Beads epic: `tdc-4za` (tasks `tdc-pvf` → `tdc-d5x` → `tdc-7xi` → `tdc-nfe`)

## Goal

The project reads its layered configuration through the Rust-backed
[`config-hierarchy`](https://github.com/jr2804/config-hierarchy) package instead of
hand-written discovery/merge code, while the typed pydantic schema, the environment
variable layer and the `CacheManager` path registry stay exactly as they are.

Observable outcome: `3gpp-crawler config doctor` lists every configuration file the
hierarchy searched, which one supplied each value and what it overrode; the hand-written
discovery, TOML/YAML/JSON parsing, text interpolation and deep merge in
`src/tdoc_crawler/config/sources.py` are gone.

## Context

- **Current state:** `src/tdoc_crawler/config/sources.py` (~320 lines) implements
  discovery over eight locations, TOML/YAML/JSON parsing, `${VAR}` text interpolation and
  a recursive deep merge. `settings.py` holds the pydantic-settings models that consume
  the merged document; `cache_manager.py` holds the runtime path registry; `export.py`
  renders the resolved config back to TOML/YAML/JSON.

- **Key files:**
  - `src/tdoc_crawler/config/sources.py` — `discover_config_files()`, `load_config_file()`,
    `merge_configs()`, `ConfigLoadError`. **Replaced by this plan.**
  - `src/tdoc_crawler/config/settings.py` — `ThreeGPPConfig` and the section models.
    **Unchanged.** Still owns the schema, the `TDC_*` env vars and the validation.
  - `src/tdoc_crawler/config/cache_manager.py` — runtime path registry. **Unchanged.**
  - `src/tdoc_crawler/config/export.py` — `config init` / `config show` rendering.
    **Unchanged**, except for the format handling in phase 3.
  - `src/tdoc_crawler/config/env_vars.py` — `ConfigEnvVar` mapping env var → config
    path. **Unchanged.**
  - `src/tdoc_crawler/cli/config_app.py` — `config init|show|validate|docs`. Extended in
    phase 3.
  - `src/tdoc_crawler/cli/config.py` — `load_cli_config()`, the single place the CLI
    loads the config. **Unchanged**, except that it gains the doctor wiring.
  - `tests/config/test_sources.py`, `tests/config/test_settings.py`,
    `tests/config/test_export.py` — the pinned behaviour.
  - `docs/config.md` — the user-facing description of discovery and precedence.

- **Patterns to follow:**
  - Discovery returns paths **lowest precedence first**; `merge_configs()` then applies
    "later wins". `config-hierarchy` returns **highest precedence first** and the
    overlay applies "first wins" — the adapter must reverse, not re-merge.
  - Errors travel as `ConfigLoadError(config_file, reason)` with `.config_file` and
    `.reason` attributes (pinned by `tests/config/test_sources.py`).
  - `ThreeGPPConfig.from_settings()` merges the files first and then calls
    `cls.model_validate(merged)`. Because `model_validate` bypasses pydantic-settings'
    sources, the documented precedence **config file > env var > default** holds by
    construction — a key present in a file wins over `TDC_*`, and a key absent from all
    files falls back to the env var. Verified:
    file `workers = 3` + `TDC_WORKERS=7` → `3`; file `timeout = 99` + `TDC_TIMEOUT=42`
    → `99`.
  - Config sections are plain pydantic models; `extra="ignore"` everywhere.

- **Dependencies:**
  - `config-hierarchy>=2026.12.3` — PyPI, `requires-python >=3.13` (the project requires
    the same), `abi3` wheels for CPython 3.13+ on manylinux x86_64/aarch64, macOS
    x64/arm64 and Windows amd64. Pulls in `cyclopts>=5.7.3` transitively.
  - `pyyaml` — already a project dependency; still needed for YAML config files.
  - Verify the wheel resolves in this environment with
    `uv add config-hierarchy && uv run python -c "import config_hierarchy"`.

- **Environment:** `TDC_*`, `TDC_EOL_*`, `TDC_CRAWL_*`, `TDC_CHECKOUT_*`, `HTTP_CACHE_*`
  env vars; `~/.config/3gpp-crawler/` for the user scope.

- **Constraints:**
  - The typed schema, the env-var layer, the `CacheManager` registry and the CLI
    surface stay as they are. Only *discovery, parsing, interpolation and merging* move.
  - `config-hierarchy` is a young project: 2 PyPI releases, last push 2026-12-06, no
    release tags on GitHub yet. The refactoring must not make the crawler unusable if
    the package stops being published — see "Rollback" below.
  - No behaviour change may ship without a docs update in the same change.

## Upstream review of `config-hierarchy`

Reviewed the library at `2026.12.3` (commit on `main`, 2026-12-06) by reading the
source and exercising the Python API. Findings, all filed upstream:

| # | Kind | Finding | Upstream issue | Status |
|---|------|---------|----------------|--------|
| 1 | Bug | `doctor --project-file` **replaces** the default project file instead of adding to it, so `myapp.toml` silently disappears from the report | [#7](https://github.com/jr2804/config-hierarchy/issues/7) | **Fixed** in `146202f` — closed |
| 2 | Bug | With several project files, all local/hidden variants are grouped ahead of all shared files, so `.myapp.toml` outranks an unrelated `extra.toml` — contradicts the documented "a local variant outranks the shared file it belongs to" | [#8](https://github.com/jr2804/config-hierarchy/issues/8) | **Fixed** in `4fddea2` — closed |
| 3 | Gap | No `${VAR}` environment interpolation; the placeholder reaches the application verbatim | [#9](https://github.com/jr2804/config-hierarchy/issues/9) | **Fixed** — `d463278` + `be4460d`, closed |
| 4 | Gap | TOML only. A YAML file fails with a raw TOML parse error that never mentions the format | [#10](https://github.com/jr2804/config-hierarchy/issues/10) | **Half fixed** — `b7c555d` adds `UnsupportedFormatError`; real YAML/JSON support parked by the owner |
| 5 | Gap | One config directory per scope, so an app with several legacy locations — each with its own `conf.d/` — cannot be expressed | [#11](https://github.com/jr2804/config-hierarchy/issues/11) | API shape settled, **not implemented** — blocked on breaking vs. additive |

Both fixes were verified from the consumer side against the current `main`: the Rust
suite passes (26 tests, including `groups_the_variants_of_every_project_file`), and the
original reproductions now behave as reported.

**Nothing is published.** The latest PyPI release is still `2026.12.3`; every upstream
commit since it carries the `[skip release]` marker, so the `version`, `wheels`,
`wheels-freethreaded`, `sdist` and `publish` jobs were all skipped on the 17:30 run.
The refactoring must pin the **first release that contains `4fddea2`** (the per-file
grouping we need for the legacy ordering) and ideally `d463278` (interpolation) and
`b7c555d` (the typed format error) — not an unreleased commit, and not `2026.12.3`.

The upstream API also gained:

- `for_app(search_parents=False, system_root=None)` (`a53078af`) — exactly what the
  tests in phase 1 need.
- `for_app(xdg_config_home=…, use_xdg=False)` (`21d24f0`) — the user scope honours
  `XDG_CONFIG_HOME`, so it is `<XDG_CONFIG_HOME>/3gpp-crawler/` instead of
  `~/.config/3gpp-crawler/`. See the target table.
- `load(paths, interpolate=True, env=…, strict=True)` (`d463278`) and
  `UnresolvedVariableError` / `UnsupportedFormatError` with `.variable` / `.path` /
  `.extension` attributes (`be4460d`).

### Feature parity

| Capability | Today | `config-hierarchy` | Plan |
|---|---|---|---|
| Layered discovery | 8 fixed locations, CWD only | project/user/system scopes, parent search | replaced (phase 2) |
| `conf.d` fragments | 2 directories | every config directory | replaced |
| Local/hidden variants | no | yes | new |
| System scope `/etc/<app>` | no | yes | new |
| Parent-directory search | no | yes | new (behaviour change) |
| Provenance per value | no | `Overlay.settings` | new (phase 3) |
| Discovery report | no | `doctor` CLI | new (phase 3) |
| TOML | yes | yes | replaced |
| YAML / JSON | yes (`conf.d` only) | no — TOML only by owner decision | kept, parsed in our adapter (phase 2) |
| `${VAR}` interpolation | yes, text level, all formats | yes, value level, opt-in | use upstream's (phase 2) |
| Env var precedence | config file > env > default | not its concern | unchanged (pydantic) |
| Explicit `--config` file | yes | `load([path])` | replaced |
| Typed schema + validation | pydantic-settings | not its concern | unchanged |
| `CacheManager` paths | yes | not its concern | unchanged |

## Decisions

Three decisions change what gets built. Each has a recommended default; the plan
proceeds on that default unless the answer changes.

### D1 — YAML/JSON config files: keep or drop?

- **Settled: keep.** Upstream decided to keep the library TOML-only for now ("might add
  JSON/YAML later, but not now"), so the formats cannot come from the library. We keep
  them anyway: `config init --format yaml|json` is a shipped command, and dropping the
  formats would produce files the loader can no longer read. Cost: ~30 lines in the
  adapter that parse YAML/JSON and inject the documents into `MergedConfig`.
- *Alternative:* TOML only — simpler, but `config init --format yaml|json` must be
  removed and the release notes must call the removal out.

### D2 — `${VAR}` interpolation: keep or drop?

- **Settled: keep, and take it from upstream.** The library now ships it
  (`load(paths, interpolate=True, env=…, strict=True)`, `d463278`), so the adapter
  calls it instead of re-implementing it. Interpolation is **off by default** and
  **strict when on** — an unset variable without a default raises
  `UnresolvedVariableError`, which carries `.variable` and `.path`.
- Two consequences for us: the placeholder has to be a quoted string
  (`timeout = "${PORT}"`), and the interpolated result is always a string, so pydantic
  coerces it back to the declared type.
- *Alternative:* drop it — credentials then only come from `TDC_EOL_*` env vars or the
  config file itself.

### D3 — Legacy project locations: keep all, or consolidate?

- **Recommended: keep all eight locations working**, with the legacy ones implemented
  through `project_files` plus a small shim for the one legacy drop-in directory
  (`.config/.3gpp-crawler/conf.d/`). This keeps the refactoring free of user-visible
  breakage; consolidation can be a separate, announced change later.
- *Alternative:* consolidate to the mise-style layout (`.config/3gpp-crawler/`,
  `3gpp-crawler.toml`, `~/.config/3gpp-crawler/`, `/etc/3gpp-crawler/`) and drop the
  legacy paths. Much cleaner, but it breaks users who have
  `.config/.3gpp-crawler/config.toml` or `.3gpp-crawler.toml` in place.

## Target discovery order

Lowest precedence first. This is the order the adapter must produce.

| # | Location | Scope | Status |
|---|----------|-------|--------|
| 1 | `/etc/3gpp-crawler/conf.d/*` | system | **new** |
| 2 | `/etc/3gpp-crawler/config.toml` | system | **new** |
| 3 | `$XDG_CONFIG_HOME/3gpp-crawler/conf.d/*` | user | unchanged path, **now honours `XDG_CONFIG_HOME`** (falls back to `~/.config`) |
| 4 | `$XDG_CONFIG_HOME/3gpp-crawler/config.toml` | user | unchanged path, **now honours `XDG_CONFIG_HOME`** (falls back to `~/.config`) |
| 5 | `<parent>/.config/3gpp-crawler/conf.d/*` | project | **new** (parent search) |
| 6 | `<parent>/.config/3gpp-crawler/config.toml` | project | **new** (parent search) |
| 7 | … same two rows for every parent directory, root first | project | **new** |
| 8 | `.config/3gpp-crawler/conf.d/*` | project | **new** (canonical drop-ins) |
| 9 | `.config/3gpp-crawler/config.toml` | project | **new** (canonical entry) |
| 10 | `.config/.3gpp-crawler/conf.d/*` | project | legacy, shimmed |
| 11 | `.config/.3gpp-crawler/config.toml` | project | legacy (named file, lowest group) |
| 12 | `.config/3gpp-crawler.toml` | project | legacy (named file) |
| 13 | `.3gpp-crawler/config.toml` | project | legacy (named file) |
| 14 | `3gpp-crawler.toml` | project | unchanged, highest shared file |
| 15 | `.3gpp-crawler.toml` | project | hidden variant of `3gpp-crawler.toml` |
| 16 | `3gpp-crawler.local.toml` | project | **new** (local variant) |
| 17 | `.3gpp-crawler.local.toml` | project | **new** (local variant, highest) |

Rows 11–17 are produced by the library's per-file rule (fixed upstream in `4fddea2`):
each named project file keeps its own group, and the groups follow the order of the
`project_files` tuple. The tuple in phase 1 is chosen so that rows 11–13 keep exactly
the relative order they have today.

This order was verified empirically against a build of the patched `main`
(`4fddea2` + `146202f`), highest precedence first:

```text
proj/.3gpp-crawler.local.toml          proj/.config/3gpp-crawler.toml
proj/3gpp-crawler.local.toml           proj/.3gpp-crawler/config.toml
proj/.3gpp-crawler.toml                proj/.config/.3gpp-crawler/config.toml
proj/3gpp-crawler.toml                 proj/.config/3gpp-crawler/config.toml
                                       proj/.config/3gpp-crawler/conf.d/50-x.toml
```

Row 10 is the one location the library cannot express: `Hierarchy` carries a single
directory per scope, so `.config/.3gpp-crawler/conf.d/` needs a shim until upstream
issue #11 lands. It sits between the canonical directory (rows 8–9) and the legacy
named files (row 11), because the library ranks **every** named project file above the
project directory — that is why the legacy `.config/.3gpp-crawler/config.toml` (row 11)
necessarily outranks the canonical `.config/3gpp-crawler/config.toml` (row 9).

### Deliberate behaviour changes

1. **Parent directories are searched.** A `3gpp-crawler.toml` in `/projects/` or in `~`
   now applies. This is the mise model and the main usability win, but it is a change
   that can surprise; it must be called out in the release notes and in `docs/config.md`.
2. **Hidden variants outrank their shared file.** `.3gpp-crawler.toml` now beats
   `3gpp-crawler.toml` (today it loses). This matches the mise convention, and the
   upstream fix in `4fddea2` made the rule explicit: *every configured file keeps its
   own group*.
3. **`conf.d` fragments rank below the directory entry in every scope.** Today the user
   scope already works that way, but the *project* scope had it inverted
   (`.config/.3gpp-crawler/conf.d/*` was ranked *above* its `config.toml`). The new order
   is consistent everywhere.
4. **`/etc/3gpp-crawler/` is a new scope** and ranks below the user scope.
5. **Local variants (`*.local.toml`) are new** and rank above their shared file.
6. **The canonical project directory ranks below the named project files.** That is the
   library's model (and mise's), not a choice we make: `3gpp-crawler.toml` in the
   project root beats `.config/3gpp-crawler/config.toml`.
7. **Interpolation moves from text level to value level.** `${VAR}` inside a TOML string
   still resolves; `${VAR}` used as a bare TOML value no longer does (it would have
   produced invalid TOML before, so this is a fix, not a loss). The interpolated result
   is always a string, so a value that was an integer becomes a string — pydantic coerces
   it back. Upstream issue #9 tracks the feature; we answered their two open questions
   there.

## Readiness

Status as of 2026-12-06: **not yet integrable from PyPI** — ready to integrate from a
git ref.

| Blocker | Owner | Detail |
|---|---|---|
| No published release with the fixes | repo owner | Every upstream commit since `2026.12.3` carries the `[skip release]` marker, so the `version`, `wheels`, `wheels-freethreaded`, `sdist` and `publish` jobs were all skipped. Drop the marker on the next commit or dispatch the release workflow, and the tag follows. Until then the plan pins a commit hash or waits. |
| #11 breaking vs. additive | repo owner | `project_dirs` is not implemented. The adapter works either way, but the phase 1 sketch changes if the single-directory fields are replaced. |
| YAML/JSON in our adapter | us | Settled (D1): the library stays TOML-only by owner decision, we parse YAML/JSON ourselves. Phase 2 work, not a blocker. |

Two upstream issues are **not** blockers: #10 (real YAML/JSON support, parked by the
owner) and #11 (multi-directory scopes, not implemented). The first is worked around in
the adapter; the second is covered by the shim until the API lands.

## Validation

Run from the repository root.

- [ ] `uv run pytest tests/config/ -v` — the config test suite passes unchanged.
- [ ] `uv run pytest -v` — the whole suite passes.
- [ ] `uv run ruff check src/ tests/` — clean.
- [ ] `mise run typecheck` — clean.
- [ ] `mise run format` — clean (mutates files).
- [ ] `3gpp-crawler config doctor` — lists the searched locations, the files in use and
      the values each one supplied.
- [ ] `3gpp-crawler config show` — prints the resolved configuration.
- [ ] `3gpp-crawler config validate` — exit 0, or exit 3 with warnings only.
- [ ] Manual parity check with one file in each of the eight legacy locations, plus one
      in `~/.config/3gpp-crawler/` — the resolved values match the table above.

## Progress

- [x] (2026-12-06) Upstream review completed, five issues filed
- [x] (2026-12-06) Plan drafted
- [x] (2026-12-06) Upstream fixes for #7 and #8 verified (Rust suite green, both
      reproductions re-run against a build of the patched `main`)
- [x] (2026-12-06) Consumer answers posted to #9, #10 and #11
- [x] (2026-12-06) Upstream shipped interpolation (#9) and the typed format error;
      D1 and D2 settled, plan updated
- [ ] Upstream release published — PyPI is still at `2026.12.3` (every commit since
      carries the `[skip release]` marker)
- [ ] Phase 1 — adapter and dependency
- [ ] Phase 2 — discovery and merge
- [ ] Phase 3 — provenance and doctor
- [ ] Phase 4 — docs, DOX, cleanup
- [ ] All validation criteria met

## Decisions log

- Decision: keep YAML/JSON and `${VAR}` interpolation in the adapter / Rationale:
  `config init --format yaml|json` ships today and the credentials workflow depends on
  interpolation / Date: 2026-12-06
- Decision: keep all eight legacy locations / Rationale: no user-visible breakage in a
  refactoring whose purpose is to swap the backend / Date: 2026-12-06
- Decision: `settings.py`, `cache_manager.py`, `export.py` and `env_vars.py` stay
  untouched / Rationale: they own the schema, the paths and the env vars, which
  `config-hierarchy` deliberately does not do / Date: 2026-12-06

## Rollback

The refactoring is contained in `config/hierarchy.py` and `config/sources.py`. If
`config-hierarchy` becomes unmaintained, reverting those two files (plus the dependency
line) restores the previous behaviour; no other module changes. This is the reason the
plan keeps every schema, path and CLI concern out of the replaced files.

## Notes

- The current `discover_config_files()` has no `home` parameter, so the user scope cannot
  be tested. `config-hierarchy` takes `cwd=` and `home=` — the adapter should expose
  both, and the tests should stop touching the real `~/.config/3gpp-crawler/`.
- `docs/config.md` currently claims "Every location accepts `.toml`, `.yaml`, `.yml`, and
  `.json`". That is wrong today: the six single-file locations are hard-coded `.toml`
  names, and only the `conf.d` directories accept the other formats. Phase 4 fixes the
  text.
- `${VAR}` interpolation is implemented but **not documented** in `docs/config.md`, and
  the existing tests only cover the YAML and JSON paths — the TOML path is untested.
  Phase 2 covers all three.
- `config-hierarchy` depends on `cyclopts`, which the project does not use (it uses
  Typer). Both can be installed side by side; the `config-hierarchy` console script also
  lands in the environment, which is why phase 3 wraps the doctor in
  `3gpp-crawler config doctor` rather than telling users to run a second binary.
