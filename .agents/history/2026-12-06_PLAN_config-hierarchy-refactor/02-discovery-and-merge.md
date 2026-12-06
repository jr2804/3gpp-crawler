# Phase 2: Rewrite discovery, parsing, interpolation and merge

Beads: `tdc-d5x`
Created: 2026-12-06
Depends on: phase 1. Blocks: phase 3.

## Goal

`src/tdoc_crawler/config/sources.py` no longer contains hand-written discovery,
parsing, interpolation or merging — it is a thin façade over the adapter that
preserves the behaviour the project already has.

## Deliverable

`discover_config_files()`, `load_config_file()` and `merge_configs()` keep their public
signatures and observable behaviour, `tests/config/` passes unchanged, and the eight
legacy locations plus the two legacy drop-in directories all still resolve.

## Tasks

### 2.1 — Discovery

- [ ] Rewrite `discover_config_files(cwd: Path | None = None, home: Path | None = None)`
      in `src/tdoc_crawler/config/sources.py`:
  - Call `discover_config_paths(cwd=cwd, home=home)` from `hierarchy.py`.
  - Reverse the result so the function keeps returning **lowest precedence first**.
  - Insert the legacy drop-in directory `.config/.3gpp-crawler/conf.d/*` (relative to
    `cwd`) between the canonical project directory and the named project files: it has
    **lower** precedence than `.config/.3gpp-crawler/config.toml` — as today, where the
    `conf.d` fragments of a directory rank below its entry — and **higher** precedence
    than the canonical `.config/3gpp-crawler/` directory. Collect it with the same
    suffix filter the project uses today (`.toml`, `.yaml`, `.yml`, `.json`,
    alphabetical).
  - Keep the parameter name `cwd` and add `home` as an optional keyword so the user
    scope becomes testable.
  - Document the order in the docstring: lowest precedence first, and list the
    locations.

### 2.2 — Parsing

- [ ] Rewrite `load_config_file(config_file: Path) -> ConfigDocument`:
  - `.toml` → `config_hierarchy.load([path])`, then take the merged document.
  - `.yaml` / `.yml` → `yaml.safe_load`, then coerce to the config value shape.
  - `.json` → `json.load`, then coerce.
  - An unsupported extension raises `UnsupportedFormatError` (`b7c555d`), which carries
    `.extension` and `.path`. Map it to
    `ConfigLoadError(path, "Unsupported file format: .ini")` — the message shape our
    CLI and our existing error handling expect.
  - Keep `_coerce_config_value()` — it is still the right guard for the shapes pydantic
    must not see.
  - Keep raising `ConfigLoadError(config_file, reason)` with `reason` starting with
    `"Parse error: "` or `"Permission denied: "`, as the existing tests assert.
  - Keep returning `{}` for a missing file.

### 2.3 — Merging

- [ ] Replace `merge_configs(configs: list[ConfigDocument]) -> ConfigDocument` with an
      overlay-based implementation:
  - Build a `MergedConfig` from the documents and call `.overlay()`; the overlay
    applies "closest wins" and deep-merges tables, replacing lists — the same rule the
    current `_deep_merge()` implements.
  - The current public contract is "later configs override earlier". Keep that
    contract by reversing the input before handing it to the overlay, so the function
    can be dropped in without touching its callers.
  - If the overlay is not a drop-in for `_deep_merge()` (check the shape-mismatch
    behaviour: a table in one file and a scalar in another), keep `_deep_merge()` as
    the merge rule and use the overlay only for provenance in phase 3. Decide by
    evidence, not by assumption — write the parity test first (2.4).

### 2.4 — Interpolation

- [ ] Delete the text-level `_interpolate_env_text()` and use the library's
      interpolation instead (`d463278`):
  - `load(paths, interpolate=True, env=…, strict=True)` — placeholders are replaced in
    string values only, `${VAR:-default}` falls back, `$${VAR}` is the literal
    `${VAR}`.
  - Interpolation runs **before** the overlay, so `Overlay.settings` reports the
    interpolated value — which is what the provenance report in phase 3 must show.
  - `strict=True` is the upstream default: an unset variable without a default raises
    `UnresolvedVariableError`. Our current behaviour leaves the placeholder in place
    (pinned by `test_interpolates_missing_env_var_as_literal`), so pass `strict=False`
    there — or adopt the louder behaviour and update that test and the docs.
    **Decision needed**; D2 in the overview assumes the loud behaviour is acceptable.
  - Map `UnresolvedVariableError` to our `ConfigLoadError(path, reason)`, keeping
    `.variable` and `.path` reachable for the CLI message.
  - The placeholder must be a quoted string (`timeout = "${PORT}"`); the result is
    always a string, so pydantic coerces it back to the declared type.

### 2.5 — Tests

- [ ] Extend `tests/config/test_sources.py`:
  - Keep every existing test passing; adjust only the ones whose assertion encodes the
    *old* discovery order, and note each change in the test docstring.
  - Add a parity test that places one file in each of the eight legacy locations plus
    the two legacy drop-in directories and asserts the resolved values in the order
    from `00-overview.md`.
  - Add an interpolation test for a **TOML** file (the current suite only covers YAML
    and JSON).
  - Add a test that an unset `${VAR}` stays literal and that `${VAR:-default}` falls
    back.
  - Add a test that the global scope is resolved against an injected `home=`, not the
    real `Path.home()`.

## Validation

Run from the repository root:

- [ ] `uv run pytest tests/config/ -v` — all pass.
- [ ] `uv run pytest -v` — the whole suite passes.
- [ ] `uv run ruff check src/ tests/` — clean.
- [ ] `mise run typecheck` — clean.
- [ ] `mise run format` — clean (mutates files).
- [ ] Manual: create one config file per legacy location in a scratch directory, run
      `3gpp-crawler config show` from it, and compare the resolved values with the
      table in `00-overview.md`.

## Progress

- [x] Discovery rewritten
- [x] Parsing rewritten
- [x] Merging rewritten
- [x] Interpolation rewritten
- [x] Tests updated and extended
- [x] Validation passed

## Decisions

- Decision: the legacy drop-in directory is shimmed in `discover_config_files()`
  rather than modelled in `Hierarchy` / Rationale: `config-hierarchy` supports one
  directory per scope (upstream issue #11); the shim is ~10 lines and disappears when
  #11 lands / Date: 2026-12-06
- Decision: interpolation moves to value level / Rationale: it works uniformly for
  TOML, YAML and JSON and cannot corrupt TOML syntax / Date: 2026-12-06
- Decision: TOML interpolation stays `strict=False` / Rationale: the pinned
  behaviour leaves an unset `${VAR}` literal; `strict=True` would raise
  `UnresolvedVariableError` and break `test_interpolates_missing_env_var_as_literal`
  / Date: 2026-12-06
- Decision: `merge_configs()` delegates to `merge_documents()` /
  Rationale: the library overlay is a parity match for the old `_deep_merge` (tables
  merge key-by-key, lists and scalars closest-wins); the parity test pins it /
  Date: 2026-12-06
- Decision: `ConfigLoadError` moved to `config/errors.py` / Rationale: breaks the
  `sources` ↔ `hierarchy` import cycle without a local import; `sources` re-exports
  it so existing imports keep working / Date: 2026-12-06

## Notes

- `config-hierarchy`'s `MergedConfig` is a plain frozen dataclass whose `files` field
  holds `ConfigFile(path, data)` entries. A YAML or JSON document can therefore be
  injected into it directly, which keeps one merge path for all three formats — worth
  checking before writing a second merge implementation.
- `MergedConfig.overlay()` reports a table/scalar mismatch by keeping the closest
  definition silently, while `tables()` raises for the same input. The project merges
  whole documents, so `overlay()` is the right call — but the parity test in 2.5 must
  pin the behaviour.
- `config-hierarchy` parses TOML natively, so text-level interpolation is no longer
  possible for TOML files. Value-level interpolation replaces it.
- The target order was verified empirically against a build of the patched upstream
  `main` (`4fddea2` + `146202f`). The library's project scope, highest precedence
  first, is: `.3gpp-crawler.local.toml`, `3gpp-crawler.local.toml`,
  `.3gpp-crawler.toml`, `3gpp-crawler.toml`, `.3gpp-crawler/config.toml`,
  `.config/3gpp-crawler.toml`, `.config/.3gpp-crawler/config.toml`,
  `.config/3gpp-crawler/config.toml`, `.config/3gpp-crawler/conf.d/*`. The legacy
  drop-in directory is **not** in that list — it is the shim this phase adds.
