"""AnimeStudio CLI (HellSeagull fork) for Honkai Studio: pinned release, installer and wrapper.

    from animestudio import cli
    cli.build_asset_map(bundles, "maps", "SR", map_name="sr_assets")
    cli.export_pictures(bundles, "out/sr", "SR", containers=cli.filter_file("SR"), map_path="maps/sr_assets.xml")

    python -m animestudio install     download + verify + unpack the pinned release (once)
    python -m animestudio help        the CLI's --help
    python -m animestudio run -- ARGS run the CLI with ARGS

The naming / library scripts are in tools/ (see tools/README.md); run them with python -I.
"""
from .version import TAG
from .install import InstallError, ensure_installed, exe_path, is_installed
from .cli import Cancelled, CliError, CliResult, build_asset_map, export_for_library, export_pictures, filter_file, help_text, run

__all__ = ["TAG", "InstallError", "ensure_installed", "exe_path", "is_installed", "Cancelled", "CliError", "CliResult",
           "build_asset_map", "export_for_library", "export_pictures", "filter_file", "help_text", "run"]
