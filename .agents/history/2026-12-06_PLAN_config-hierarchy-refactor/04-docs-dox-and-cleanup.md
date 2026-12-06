# Phase 4: Documentation, DOX and cleanup

Beads: `tdc-nfe`
Created: 2026-12-06
Depends on: phase 3.

## Goal

The durable documentation describes the shipped behaviour, the replaced code is gone,
and the DOX chain is current.

## Deliverable

`docs/config.md`, `src/tdoc_crawler/config/AGENTS.md`, `.agents/FILES.md`,
`.agents/TOOLS.md` and the root `AGENTS.md` describe the new discovery model; the
hand-written discovery/merge/interpolation code is deleted; the full verification
suite is clean.

## Tasks

### 4.1 — User-facing docs

- [ ] Rewrite the "Config File Discovery" section of `docs/config.md`:
  - The four scopes (system, user, project directory, project file) and the full
    location list in the order from `00-overview.md`.
  - The precedence rules, including the new parent-directory search, the system scope
    and the local variants.
  - The deliberate behaviour changes (parent search, hidden variants winning, `conf.d`
    ranking below the directory entry in every scope).
  - The `${VAR}` interpolation — currently **undocumented**; document the value-level
    semantics and the `${VAR:-default}` form.
  - Correct the wrong claim that "every location accepts `.toml`, `.yaml`, `.yml`, and
    `.json`": the single-file locations are TOML only, the `conf.d` directories take all
    four.
  - The new `config doctor` and `config show --sources` commands.
- [ ] Check the other docs that mention configuration:
  `docs/index.md`, `docs/development.md`, `README.md`, `.env.example` — update only
  what the change touches.
- [ ] Note in the docs that a config file found in a **parent** directory applies, so
  users are not surprised by a file they forgot about.

### 4.2 — DOX pass

- [ ] `src/tdoc_crawler/config/AGENTS.md` — rewrite the "Config discovery" section:
  the hierarchy now comes from `config-hierarchy`, the adapter lives in
  `config/hierarchy.py`, and the precedence rules are the mise-style ones. Keep the
  section on `ThreeGPPConfig`, `CacheManager` and the env-var prefixes as they are —
  that part did not change. Stay within the 250-line subtree budget.
- [ ] `.agents/FILES.md` — add a row for the config hierarchy source of truth:
  `src/tdoc_crawler/config/hierarchy.py` owns the `Hierarchy` and the discovery order.
- [ ] `.agents/TOOLS.md` — record `config-hierarchy` as a project dependency and the
  `config-hierarchy doctor` command as available for inspecting a hierarchy.
- [ ] Root `AGENTS.md` — check whether the "Project rules" list needs a rule about the
  config backend. Only add one if it states something the subtree docs do not already
  cover (reference, do not restate).
- [ ] `.agents/HISTORY.md` — record the decision to adopt `config-hierarchy` and the
  behaviour changes, with the date. One entry, not a log.

### 4.3 — Cleanup

- [ ] Delete the code the refactor replaces from `src/tdoc_crawler/config/sources.py`:
  `discover_config_files()`'s hand-rolled path list, `_load_toml()`, `_load_yaml()`,
  `_load_json()`, `_interpolate_env_text()` (text level), `_deep_merge()` and
  `_collect_conf_d()` / `_add_if_exists()` if unused.
- [ ] Remove any now-dead exports from `src/tdoc_crawler/config/__init__.py` and check
  that `grep -rn "merge_configs\|_deep_merge\|_interpolate_env_text" src/ tests/` finds
  nothing.
- [ ] Keep the public names `discover_config_files`, `load_config_file`,
  `merge_configs` and `ConfigLoadError` importable from `tdoc_crawler.config` — they
  are part of the library surface.

### 4.4 — Release notes

- [ ] Add the behaviour changes to the release notes source
      (`scripts/release_notes.py` reads the changelog / commit history — check what it
      consumes) so the published release calls them out:
  - parent directories are searched,
  - `/etc/3gpp-crawler/` is a new scope,
  - hidden and `.local` variants rank above their shared file,
  - `conf.d` fragments now rank below the directory entry in every scope.

## Validation

Run from the repository root:

- [ ] `mise run format` — clean (mutates files).
- [ ] `mise run lint` — clean (mutates files).
- [ ] `mise run typecheck` — clean.
- [ ] `uv run pytest -v` — the whole suite passes.
- [ ] `uv run ruff check src/ tests/` — clean.
- [ ] `mise run docs` — the documentation site builds.
- [ ] `grep -rn "merge_configs\|_deep_merge\|_interpolate_env_text" src/ tests/` — no
      hits outside the public façade.
- [ ] Read `docs/config.md` end to end against the shipped behaviour.

## Progress

- [ ] `docs/config.md` rewritten
- [ ] Other docs updated
- [ ] DOX pass done (config subtree, `.agents/FILES.md`, `.agents/TOOLS.md`, root
      `AGENTS.md`, `.agents/HISTORY.md`)
- [ ] Dead code removed
- [ ] Release notes updated
- [ ] Validation passed

## Decisions

- Decision: archive the plan to `.agents/history/` when the work lands / Rationale:
  the archive trigger is plan completion / Date: 2026-12-06

## Notes

- `.agents/plans/` is gitignored — the plan is a working artifact and must not be
  committed. Only the code, the docs and the DOX files are.
- `docs/config.md` is referenced from `docs/index.md` and the docs navigation in both
  `zensical.toml` and `mkdocs.yml`; the page keeps its path, so no nav change is
  needed.
- The project uses two documentation builders (`mise run docs` with zensical, and
  `mkdocs build --strict` in `.github/workflows/docs.yml`). Both must stay clean.
