# Phase 3: Provenance and the config doctor

Beads: `tdc-7xi`
Created: 2026-12-06
Depends on: phase 2. Blocks: phase 4.

## Goal

The configuration layer explains itself: `3gpp-crawler config show --sources` names the
file behind every value, and `3gpp-crawler config doctor` reports what was searched,
what was used and what was overridden.

## Deliverable

Both commands work on the `3gpp-crawler` management app, are covered by CLI tests, and
the information they show comes from the library's provenance data rather than from a
second, hand-written lookup.

## Tasks

### 3.1 — Carry the provenance through the load path

- [ ] Extend `src/tdoc_crawler/config/settings.py` so `ThreeGPPConfig.from_settings()`
      can return the provenance next to the config. Prefer a separate accessor over a
      changed return type, so the 18 existing `from_settings()` call sites
      (`src/tdoc_crawler/cli/**`, `src/tdoc_crawler/mcp_server.py`) stay untouched:
      - `ThreeGPPConfig.from_settings(...)` — unchanged signature.
  - `ThreeGPPConfig.resolve(config_file=None, cwd=None, home=None) -> ResolvedConfig`
    — new: returns the config **and** the `Overlay` (winning file per key, plus the
    overridden values) **and** the list of searched locations.
  - `ResolvedConfig` is a frozen dataclass in `config/hierarchy.py`:
    `config: ThreeGPPConfig`, `settings: tuple[Setting, ...]`, `locations: tuple[Location, ...]`.
    Importing `ThreeGPPConfig` into `hierarchy.py` would be circular — put
    `ResolvedConfig` in `config/sources.py` or a new `config/resolution.py` instead.
- [ ] `Overlay.settings` gives `key`, `value`, `path` and `overridden`. The project key
      paths (`crawl.workers`) map directly onto `ConfigEnvVar` values
      (`crawl.working_group` → `"crawl.working_group"`), so the provenance can be
      rendered with the same dotted paths the rest of the project uses.

### 3.2 — `config show --sources`

- [ ] Extend `config_show` in `src/tdoc_crawler/cli/config_app.py`:
  - Add `--sources` (bool): print, for every setting, the dotted key, the value and the
    file it came from; list overridden values with their origin.
  - Reuse the existing `ConfigExporter` for the plain output; add a separate renderer
    for the provenance table. Keep the current output byte-identical when `--sources`
    is not given.
  - The `--output` option currently controls the serialization format (toml/yaml/json).
    Provenance is a table, not a document — render it as a Rich table and say so in the
    help text.

### 3.3 — `config doctor`

- [ ] Add a `doctor` command to `src/tdoc_crawler/cli/config_app.py`:
  - Reports the searched locations (`Hierarchy.locations()`), which of them exist, the
    files that were used, the settings they supplied and what was overridden.
  - Reports parse errors per file, and exits `1` when a discovered file could not be
    read or parsed — matching the upstream doctor's contract.
  - Exit `0` when everything parsed.
  - The command lives in the project, not as a second console script, so users have
    one binary. Call the library directly; do **not** shell out to
    `config-hierarchy doctor`.
  - Upstream issue #7 (`doctor --project-file` replaces instead of adds) does not
    affect this command, because it builds the hierarchy itself rather than going
    through the upstream CLI. Keep it that way — do not depend on #7 being fixed.

### 3.4 — `config init` and `config validate`

- [ ] `config init --format yaml|json` (in `src/tdoc_crawler/cli/config_app.py`,
      `ConfigExporter` in `src/tdoc_crawler/config/export.py`) keeps working — decision
      D1 keeps the YAML and JSON formats. Verify the generated YAML and JSON files are
      readable back by the new loader; add a round-trip test:
      `config init <file> --format yaml` → load it → the resolved config equals the
      defaults.
- [ ] `config validate --file <file>` currently syntax-checks with `tomllib` only, so a
      YAML file is reported as a syntax error. Extend it to use the new
      `load_config_file()`, so the exit codes stay meaningful for every supported
      format:
  - `0` valid, `1` syntax error, `2` validation error, `3` warnings only.

### 3.5 — Tests

- [ ] `tests/test_cli.py` (or a new `tests/config/test_config_cli.py`):
  - `config show --sources` prints the file behind each value.
  - `config doctor` exits `0` with no config files present, and exits `1` when a
    discovered file has invalid TOML.
  - `config validate --file` on a YAML file exits `0` when the YAML is valid.
  - `config init --format yaml` → load → defaults.

## Validation

Run from the repository root:

- [ ] `3gpp-crawler config doctor` — prints the searched locations and the files in use.
- [ ] `3gpp-crawler config doctor --json` — machine-readable output.
- [ ] `3gpp-crawler config show --sources` — every value names its file.
- [ ] `3gpp-crawler config validate` — exit code 0 or 3.
- [ ] `uv run pytest tests/ -v` — the whole suite passes.
- [ ] `uv run ruff check src/ tests/` — clean.
- [ ] `mise run typecheck` — clean.
- [ ] `mise run format` — clean (mutates files).

## Progress

- [x] Provenance carried through the load path
- [x] `config show --sources` implemented
- [x] `config doctor` implemented
- [x] `config init` / `config validate` updated
- [x] Tests written
- [x] Validation passed

## Decisions

- Decision: `ResolvedConfig` lives in `config/resolution.py` (not `hierarchy.py` or
  `sources.py`) / Rationale: it needs `ThreeGPPConfig` only for typing, and keeping it
  out of `hierarchy.py` avoids the circular import; `sources.py` stays a pure file
  façade / Date: 2026-12-06
- Decision: provenance is rendered as plain indented lines, not a Rich table /
  Rationale: Rich truncates long absolute file paths at 80 columns in non-TTY output,
  which hides the file name that provenance exists to show / Date: 2026-12-06
- Decision: `config init --format yaml` now serializes through
  `_resolve_paths_for_json()` with `yaml.safe_dump` / Rationale: `yaml.dump` emitted
  `!!python/object` tags for `Path` and `StrEnum`, so generated YAML was unreadable by
  `safe_load` / Date: 2026-12-06
- Decision: provenance is exposed through a new `resolve()` accessor, not by changing
  `from_settings()` / Rationale: 18 call sites would otherwise change for no benefit,
  and the new type keeps the public API stable / Date: 2026-12-06
- Decision: the doctor is a project command, not the upstream console script /
  Rationale: one binary for the user, and no dependency on upstream issue #7 /
  Date: 2026-12-06

## Notes

- The management app is `3gpp-crawler` (`src/tdoc_crawler/cli/mgmt_app.py`); `config`
  is **not** mounted on `tdoc-crawler`. Keep it that way — `config/AGENTS.md` records it.
- `ConfigExporter._get_all_fields()` walks a hard-coded list of section names
  (`path`, `http`, `credentials`, `crawl`, `checkout`, `extract`, `output`,
  `http_cache`, `ai`). Several of those sections do not exist on `ThreeGPPConfig`.
  The `hasattr` guard hides it. Leave it alone — it is out of scope for this plan, but
  note it in the phase 4 cleanup.
- The overlay reports the winning file per key path. A key that only exists in a file
  with no override still appears in `Overlay.settings`; a table that was never
  overridden does not. Confirm the exact filter behaviour against the library before
  writing the renderer.
