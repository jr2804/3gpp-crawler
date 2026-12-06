# Phase 1: Dependency and adapter layer

Beads: `tdc-pvf`
Created: 2026-12-06
Depends on: nothing. Blocks: phase 2.

## Goal

`config-hierarchy` is installed and the project owns a single, small module that knows
how to turn the project's layout into a `Hierarchy` and how to read it.

## Deliverable

`src/tdoc_crawler/config/hierarchy.py` exists, `uv run python -c "import config_hierarchy"`
succeeds inside the project venv, and the existing test suite is unchanged.

## Tasks

- [ ] `uv add "config-hierarchy>=<first release containing 4fddea2, d463278 and b7c555d>"`
      — add the dependency to `pyproject.toml` and `uv.lock`. Confirm the resolved wheel
      is the prebuilt `abi3` one (`uv pip show config-hierarchy`), not a source build.
      **Do not pin `2026.12.3`** — that release predates every upstream fix. As of
      2026-12-06 they are on `main` only: every commit since carries the
      `[skip release]` marker, so the `version`, `wheels`, `wheels-freethreaded`,
      `sdist` and `publish` jobs were all skipped. Wait for the tag, or pin a commit
      hash if the release does not come.
- [ ] Create `src/tdoc_crawler/config/hierarchy.py` with:
  - `PROJECT_DIR_NAME = "3gpp-crawler"` — the application name used for every scope.
  - `build_hierarchy() -> Hierarchy` — returns the project hierarchy:
    ```python
    Hierarchy.for_app(
        PROJECT_DIR_NAME,
        system_root=Path("/etc"),
        project_files=(
            "3gpp-crawler.toml",
            ".3gpp-crawler/config.toml",
            ".config/3gpp-crawler.toml",
            ".config/.3gpp-crawler/config.toml",
        ),
    )
    ```
    `for_app()` gives the canonical `.config/3gpp-crawler/` project and user
    directories, the `/etc/3gpp-crawler/` system scope and the parent walk for free.
    The `project_files` tuple is **highest precedence first** — `config-hierarchy`
    resolves the first entry as the winner. The order above reproduces the relative
    order the legacy locations have today: `.config/.3gpp-crawler/config.toml` <
    `.config/3gpp-crawler.toml` < `.3gpp-crawler/config.toml` < `.3gpp-crawler.toml` <
    `3gpp-crawler.toml`. The tuple is written in the reverse of that, because the
    library resolves the first entry as the winner.
    Upstream rule (fixed in `4fddea2`): *every configured file keeps its own group* —
    the variants of `3gpp-crawler.toml` (`.3gpp-crawler.local.toml`,
    `3gpp-crawler.local.toml`, `.3gpp-crawler.toml`) rank above the shared
    `3gpp-crawler.toml` and below the next group.
  - `discover_config_paths(cwd: Path | None = None, home: Path | None = None) -> list[Path]`
    — thin wrapper over `Hierarchy.discover(cwd=, home=)` returning the paths **highest
    precedence first**. The `home` parameter is new: the current code hard-codes
    `Path.home()` and cannot be tested.
  - `load_config(paths: Sequence[Path]) -> MergedConfig` — wrapper over
    `config_hierarchy.load`.
  - `overlay(config: MergedConfig) -> Overlay` — wrapper over `MergedConfig.overlay`.
  - `translate_error(exc: HierarchyError) -> ConfigLoadError` — converts the library's
    error into the project's error type. Keep the failing path in the message:
    `ConfigLoadError(path, reason)`.
- [ ] Keep `ConfigLoadError` in `src/tdoc_crawler/config/sources.py` where it lives
      today, and import it into `hierarchy.py`. Do **not** move it — `tests/config/
      test_sources.py` imports it from `tdoc_crawler.config`, and that import path
      stays valid either way, but keeping it avoids a circular import between
      `sources.py` and `hierarchy.py`.
- [ ] Export the new module from `src/tdoc_crawler/config/__init__.py`:
      `build_hierarchy`, `discover_config_paths`, `load_config`, `overlay`. Keep the
      existing exports untouched.
- [ ] Add `tests/config/test_hierarchy.py`:
  - `build_hierarchy()` returns the expected `project_dir`, `user_dir`,
    `project_files` and `system_dir`.
  - `discover_config_paths()` with an injected `cwd=` and `home=` finds a file in each
    scope and orders them highest precedence first.
  - `translate_error()` produces a `ConfigLoadError` whose `.config_file` is the
    offending path.

## Validation

Run from the repository root:

- [ ] `uv run python -c "import config_hierarchy; print(config_hierarchy.__version__)"`
      — prints the version.
- [ ] `uv run pytest tests/config/ -v` — all existing config tests pass, unmodified.
- [ ] `uv run pytest -v` — the whole suite passes.
- [ ] `uv run ruff check src/ tests/` — clean.
- [ ] `mise run typecheck` — clean.

## Progress

- [x] Dependency added
- [x] `hierarchy.py` written
- [x] `tests/config/test_hierarchy.py` written
- [x] Validation passed

## Decisions

- Decision: pin `config-hierarchy` to commit `abf05470ce28a53135c2efd52986252d5b65d7d3` instead of a release /
  Rationale: no release contains `4fddea2`, `d463278` and `b7c555d` yet (all later commits carry
  `[skip release]`); the pin is a source build, so `uv sync` needs a real `cargo` on `PATH` /
  Date: 2026-12-06

- Decision: the hierarchy lives in a new module instead of inside `sources.py` /
  Rationale: `sources.py` becomes the thin public façade over the adapter, and the
  adapter stays testable on its own / Date: 2026-12-06
- Decision: `discover_config_paths()` returns highest precedence first, the inverse of
  today's `discover_config_files()` / Rationale: it matches the library and removes a
  reversal step from the merge; phase 2 owns the conversion / Date: 2026-12-06

## Notes

- `config-hierarchy` pulls in `cyclopts>=5.7.3`. The project uses Typer; the two do not
  conflict (different import names), but `uv add` will show the new transitive
  dependency — do not try to remove it.
- `Hierarchy` is a frozen dataclass with `project_dir`, `user_dir`, `project_files`,
  `system_dir`, `entry` (`config.toml`), `dropins` (`conf.d`) and `search_parents`.
  Only `project_dir`/`user_dir`/`system_dir` carry a drop-in directory, which is why
  the legacy `.config/.3gpp-crawler/conf.d/` needs the shim in phase 2.
- `Hierarchy.for_app()` gained `search_parents=False` and `system_root=None` in
  `a53078af`. Both are useful here: `search_parents=False` keeps the parent walk out
  of the unit tests, and `system_root=None` drops the `/etc` scope. The adapter builds
  the `Hierarchy` explicitly, so they only matter for the test fixtures.
- The upstream fixes are verified but **not published** (see the version note above).
  Until a release carries them, `uv add config-hierarchy` resolves to `2026.12.3`,
  which still groups all local variants ahead of all shared files.
- Upstream issue #11 will replace `project_dir` / `user_dir` / `system_dir` with
  sequences. The API shape is settled; the breaking-vs-additive choice is still open.
  The sketch above targets the **current** API, which is what exists today. If the
  fields are replaced, it becomes `project_dirs=(Path(".config/3gpp-crawler"),)` — and
  the legacy drop-in directory can move into the sequence, which removes the phase 2
  shim. Keep the shim until then.
- The user scope honours `XDG_CONFIG_HOME` (`21d24f0`): `for_app(xdg_config_home=…,
  use_xdg=False)` forces or disables it. Our project hard-codes
  `~/.config/3gpp-crawler/` today, so honouring XDG is a behaviour change — pass
  `use_xdg=False` to keep today's path, or accept the change and document it. The
  overview's target table assumes the XDG-aware path.
