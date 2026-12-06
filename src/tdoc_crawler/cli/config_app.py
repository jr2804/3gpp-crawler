"""Config management CLI commands."""

from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError
from pydantic_core import PydanticUndefined
from rich import print as rprint
from rich.console import Console
from rich.table import Table

from tdoc_crawler.cli._shared import GlobSafeTyper
from tdoc_crawler.cli.constants import HELP_PANEL_CONFIG, SECTION_DESCRIPTIONS
from tdoc_crawler.config.export import ConfigExporter, ConfigFormat
from tdoc_crawler.config.resolution import ResolvedConfig
from tdoc_crawler.config.settings import ThreeGPPConfig
from tdoc_crawler.config.sources import ConfigLoadError, load_config_file

console = Console()

ConfigInitPathArgument = Annotated[
    Path,
    typer.Argument(help="Output file path"),
]
ConfigInitFormatOption = Annotated[
    ConfigFormat,
    typer.Option("--format", "-f", help="File format (toml, yaml, json)"),
]
ConfigInitForceOption = Annotated[
    bool,
    typer.Option("--force", help="Overwrite existing file"),
]
ConfigOutputOption = Annotated[
    ConfigFormat,
    typer.Option("--output", "-o", help="Output format (toml, yaml, json)"),
]
ConfigShowSourcesOption = Annotated[
    bool,
    typer.Option("--sources", help="Show the file each setting came from"),
]
ConfigDoctorJsonOption = Annotated[
    bool,
    typer.Option("--json", help="Emit machine-readable JSON"),
]
ConfigValidateFileOption = Annotated[
    Path | None,
    typer.Option("--file", "-f", help="Validate specific config file instead of discovered config"),
]
ConfigValidateStrictOption = Annotated[
    bool,
    typer.Option("--strict", help="Treat warnings as errors (exit 2)"),
]
ConfigDocsSectionOption = Annotated[
    str | None,
    typer.Option("--section", "-s", help="Show specific section (path, http, credentials, crawl, checkout, extract)"),
]

config_app = GlobSafeTyper(help="Manage configuration")


@config_app.command("init", rich_help_panel=HELP_PANEL_CONFIG)
def config_init(
    output: ConfigInitPathArgument,
    format: ConfigInitFormatOption = ConfigFormat.TOML,
    force: ConfigInitForceOption = False,
) -> None:
    """Generate default configuration file."""
    exporter = ConfigExporter()

    try:
        exporter.save(output, format=format, force=force)
        rprint(f"[green]Configuration written to:[/green] {output}")
    except FileExistsError as e:
        rprint(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)


@config_app.command("show", rich_help_panel=HELP_PANEL_CONFIG)
def config_show(
    output: ConfigOutputOption = ConfigFormat.TOML,
    sources: ConfigShowSourcesOption = False,
) -> None:
    """Display current configuration (stdout).

    With ``--sources``, print a provenance table instead of the exported
    file: every setting, its winning value, the file that supplied it, and
    any values it overrode.
    """
    if sources:
        _print_sources(ThreeGPPConfig.resolve())
        return
    typer.echo(ConfigExporter(ThreeGPPConfig.from_settings()).export(output))


def _print_sources(resolved: ResolvedConfig[ThreeGPPConfig]) -> None:
    """Print the origin of every resolved setting."""
    _print_settings(resolved, "Configuration sources")


@config_app.command("doctor", rich_help_panel=HELP_PANEL_CONFIG)
def config_doctor(json_output: ConfigDoctorJsonOption = False) -> None:
    """Explain configuration discovery and report broken files.

    Lists every searched location, which files were used, the settings each
    file supplied, and any file that could not be parsed. Exits 1 when a
    discovered file is unreadable or invalid, 0 otherwise.
    """
    resolved = ThreeGPPConfig.resolve()

    if json_output:
        typer.echo(json.dumps(_doctor_payload(resolved), default=str, indent=2))
    else:
        _print_doctor_report(resolved)

    if resolved.problems:
        raise typer.Exit(1)


def _doctor_payload(resolved: ResolvedConfig[ThreeGPPConfig]) -> dict[str, object]:
    """Build the machine-readable doctor report."""
    return {
        "locations": [
            {
                "path": str(location.path),
                "scope": location.scope,
                "local": location.local,
                "dropin": location.dropin,
                "exists": location.path.exists(),
                "used": location.path in resolved.used_files,
            }
            for location in resolved.locations
        ],
        "problems": [{"path": str(problem.path), "reason": problem.reason} for problem in resolved.problems],
        "settings": [
            {
                "key": setting.key,
                "value": setting.value,
                "file": str(setting.path),
                "overridden": [{"value": loser.value, "file": str(loser.path)} for loser in setting.overridden],
            }
            for setting in sorted(resolved.settings, key=lambda item: item.key)
        ],
    }


def _print_doctor_report(resolved: ResolvedConfig[ThreeGPPConfig]) -> None:
    """Print the human-readable doctor report."""
    rprint("[bold]Searched locations[/bold]")
    for location in resolved.locations:
        marker = "[green]✓[/green]" if location.path.exists() else "[dim]·[/dim]"
        used = " [cyan](used)[/cyan]" if location.path in resolved.used_files else ""
        kind = location.scope
        if location.local:
            kind += ", local"
        if location.dropin:
            kind += ", drop-in"
        rprint(f"  {marker} {location.path} [dim]({kind})[/dim]{used}")

    rprint()
    if resolved.problems:
        rprint("[red]Problems:[/red]")
        for problem in resolved.problems:
            rprint(f"  • {problem.path}: {problem.reason}")
    else:
        rprint("[green]✓ All discovered config files parsed[/green]")

    rprint()
    _print_settings(resolved, "Supplied settings")


def _print_settings(resolved: ResolvedConfig[ThreeGPPConfig], title: str) -> None:
    """Print every setting with its winning file and overridden values."""
    if not resolved.settings:
        rprint("[dim]No configuration settings were supplied by config files.[/dim]")
        return

    console.print(f"[bold]{title}[/bold]", soft_wrap=True)
    for setting in sorted(resolved.settings, key=lambda item: item.key):
        console.print(f"  [cyan]{setting.key}[/cyan] = {_format_setting_value(setting.value)}", soft_wrap=True)
        console.print(f"      [dim]from {setting.path}[/dim]", soft_wrap=True)
        for loser in setting.overridden:
            console.print(f"      [dim]overridden: {_format_setting_value(loser.value)} from {loser.path}[/dim]", soft_wrap=True)


def _format_setting_value(value: object) -> str:
    """Render a configuration value for a table or JSON payload."""
    if isinstance(value, (dict, list)):
        return json.dumps(value, default=str, sort_keys=True)
    return str(value)


@config_app.command("validate", rich_help_panel=HELP_PANEL_CONFIG)
def config_validate(
    file: ConfigValidateFileOption = None,
    strict: ConfigValidateStrictOption = False,
) -> None:
    """Validate configuration files.

    Exit codes:
    - 0: All valid
    - 1: Syntax error
    - 2: Validation error (bad values)
    - 3: Warnings only (ok to proceed, or --strict treats warnings as errors)
    """
    if file:
        config = _validate_from_file(file)
    else:
        try:
            config = ThreeGPPConfig.from_settings()
        except ValidationError as e:
            rprint("[red]Validation error in discovered config:[/red]")
            for error in e.errors():
                rprint(f"  {error['loc']}: {error['msg']}")
            raise typer.Exit(2)
        except Exception as e:
            rprint(f"[red]Error loading config:[/red] {e}")
            raise typer.Exit(1)

    issues = _validate_config_values(config)
    _display_validation_results(issues, strict)


def _validate_config_values(config: ThreeGPPConfig) -> list[tuple[str, str]]:
    """Validate config values and return list of (severity, message) tuples."""
    issues: list[tuple[str, str]] = []

    # Check cache_dir
    cache_dir = config.path.cache_dir
    exists, detail = _check_dir_exists(cache_dir)
    if not exists:
        issues.append(("error", f"cache_dir does not exist and cannot be created: {cache_dir}{detail}"))
    elif detail:
        issues.append(("warning", f"cache_dir will be created: {cache_dir}"))

    # Check timeout range
    if config.http.timeout < 1:
        issues.append(("error", f"http.timeout must be >= 1, got {config.http.timeout}"))

    # Check max_retries range
    if config.http.max_retries < 0:
        issues.append(("error", f"http.max_retries must be >= 0, got {config.http.max_retries}"))

    # Check cache_ttl range
    if config.http.cache_ttl < 0:
        issues.append(("error", f"http.cache_ttl must be >= 0, got {config.http.cache_ttl}"))

    # Check workers range
    if config.crawl.workers < 1 or config.crawl.workers > 32:
        issues.append(("error", f"crawl.workers must be 1-32, got {config.crawl.workers}"))

    # Check limit range
    if config.crawl.limit < 1:
        issues.append(("error", f"crawl.limit must be >= 1, got {config.crawl.limit}"))

    # Warnings for missing optional credentials
    if not config.credentials.has_credentials:
        issues.append(("warning", "credentials not set (username/password); some features may require authentication"))

    # Warnings for missing optional filters
    if config.crawl.working_group is None and config.crawl.sub_group is None:
        issues.append(("warning", "crawl.working_group/sub_group not set (no default scope filter; commands use -w/-s or crawl all)"))

    return issues


def _check_dir_exists(target_dir: Path) -> tuple[bool, str]:
    """Check if a directory exists or can be created."""
    if target_dir.exists():
        return True, ""
    try:
        target_dir.parent.mkdir(parents=True, exist_ok=True)
        return True, " (will be created)"
    except PermissionError:
        return False, " (permission denied)"
    except OSError as e:
        return False, f" ({e})"


def _validate_from_file(file: Path) -> ThreeGPPConfig:
    """Load config from a specific file with validation."""
    if not file.exists():
        rprint(f"[red]Error: File not found:[/red] {file}")
        raise typer.Exit(1)

    # Syntax check through the same loader used by discovery, so TOML,
    # YAML and JSON files are all accepted.
    try:
        load_config_file(file)
    except ConfigLoadError as e:
        rprint(f"[red]Syntax error in {file}:[/red]")
        rprint(f"  {e}")
        raise typer.Exit(1)

    # Load and validate
    try:
        return ThreeGPPConfig.from_settings(config_file=file)
    except ValidationError as e:
        rprint(f"[red]Validation error in {file}:[/red]")
        for error in e.errors():
            rprint(f"  {error['loc']}: {error['msg']}")
        raise typer.Exit(2)


def _display_validation_results(issues: list[tuple[str, str]], strict: bool) -> None:
    """Display validation results and exit with appropriate code."""
    errors = [msg for sev, msg in issues if sev == "error"]
    warnings = [msg for sev, msg in issues if sev == "warning"]

    if errors:
        rprint("[red]Errors:[/red]")
        for error in errors:
            rprint(f"  • {error}")
        rprint()

    if warnings:
        rprint("[yellow]Warnings:[/yellow]")
        for warning in warnings:
            rprint(f"  • {warning}")
        rprint()

    if not errors and not warnings:
        rprint("[green]✓ Configuration is valid[/green]")
        raise typer.Exit(0)

    if errors:
        raise typer.Exit(2)

    # Warnings only
    if strict:
        rprint("[red]Warnings treated as errors (--strict)[/red]")
        raise typer.Exit(2)

    rprint("[yellow]Configuration is valid (with warnings)[/yellow]")
    raise typer.Exit(3)


@config_app.command("docs", rich_help_panel=HELP_PANEL_CONFIG)
def config_docs(
    section: ConfigDocsSectionOption = None,
) -> None:
    """Show configuration documentation.

    Shows all sections or a specific section if --section is provided.
    Each section shows field names, types, defaults, and descriptions.
    """
    # Build documentation table
    sections: dict[str, list[dict]] = {
        "path": [],
        "http": [],
        "credentials": [],
        "crawl": [],
        "checkout": [],
        "extract": [],
    }

    # Introspect ThreeGPPConfig
    config = ThreeGPPConfig()
    config_data = config.model_dump()

    for section_name, section_model in [
        ("path", config.path),
        ("http", config.http),
        ("credentials", config.credentials),
        ("crawl", config.crawl),
        ("checkout", config.checkout),
        ("extract", config.extract),
    ]:
        model_cls = type(section_model)
        fields = model_cls.model_fields

        for field_name, field_info in fields.items():
            description = field_info.description or ""
            default: object = field_info.get_default(call_default_factory=True)
            if callable(default) or default is PydanticUndefined:
                default = None

            # Get current value
            value = config_data.get(section_name, {}).get(field_name)

            sections[section_name].append(
                {
                    "field": field_name,
                    "type": _format_field_type(field_info.annotation),
                    "default": default,
                    "value": value,
                    "description": description,
                },
            )

    if section:
        # Show specific section
        section_lower = section.lower()
        if section_lower not in sections:
            available = ", ".join(sections.keys())
            rprint(f"[red]Unknown section:[/red] {section}")
            rprint(f"Available sections: {available}")
            raise typer.Exit(1)

        _print_section_docs(section_lower, sections[section_lower], SECTION_DESCRIPTIONS.get(section_lower, ""))
    else:
        # Show all sections
        for section_name, fields_list in sections.items():
            _print_section_docs(section_name, fields_list, SECTION_DESCRIPTIONS.get(section_name, ""))
            if section_name != "extract":
                rprint()


def _format_field_type(annotation: object) -> str:
    """Render a config field annotation for the docs table.

    String enums are reported as ``str`` because that is how they are set
    in config files and environment variables; their allowed values live
    in the field description.
    """
    if isinstance(annotation, type) and issubclass(annotation, StrEnum):
        return "str"
    name = getattr(annotation, "__name__", None)
    return name if isinstance(name, str) else str(annotation)


def _print_section_docs(section: str, fields: list[dict], description: str) -> None:
    """Print documentation for a single section."""
    title = section.upper() if section == "http" else section.capitalize()
    rprint(f"[bold]{title} Settings[/bold]")
    if description:
        rprint(f"[dim]{description}[/dim]")
    rprint()

    table = Table(show_header=True, header_style="bold blue")
    table.add_column("Field", style="cyan")
    table.add_column("Type")
    table.add_column("Default")
    table.add_column("Description")

    for field in fields:
        desc = field["description"]
        default_str = str(field["default"]) if field["default"] is not None else "(none)"
        table.add_row(
            field["field"],
            field["type"],
            default_str,
            desc[:60] + "..." if len(desc) > 60 else desc,
        )

    console.print(table)


__all__ = ["config_app"]
