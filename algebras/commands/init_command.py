"""
Initialize a new Algebras project
"""

import os
import click
from colorama import Fore

from algebras.config import Config
from algebras.services.file_scanner import FileScanner
from algebras.utils.source_guidance import create_source_file_advice


def _finds_source_files(config: Config) -> bool:
    """True if the commands find source files with this config, other than as a last resort."""
    scanner = FileScanner(config=config)
    source_files = scanner.group_files_by_language().get(config.get_source_language(), [])
    return any(f not in scanner.last_resort_files for f in source_files) or bool(scanner.multi_language_files())


def _print_unlisted(config: Config, unlisted: dict) -> None:
    """Show the mappings of detected source files that the config does not list."""
    click.echo("These files look like source files but are not listed in it. To translate them, add:")
    click.echo("  source_files:")
    for source_file, source_config in unlisted.items():
        click.echo(f'    "{source_file}":')
        click.echo(f'      destination_path: "{source_config["destination_path"]}"')
    if not config.get_source_files():
        click.echo("Once source_files has entries, only the files listed there are translated.")


def execute(force: bool = False, verbose: bool = False, provider: str = None, config_file: str = None) -> None:
    """
    Initialize a new Algebras project.
    
    Args:
        force: If a config file exists, add detected source files to it if none are found with it (the rest is kept).
        verbose: Show detailed information about locale detection.
        provider: Set the default provider (e.g., 'algebras-ai')
        config_file: Path to custom config file (optional)
    """
    config = Config(config_file)
    
    if config.exists() and not force:
        click.echo(f"{Fore.YELLOW}Config file already exists. Use --force to add detected source files if it has none.\x1b[0m")
        return
    
    click.echo(f"{Fore.GREEN}Initializing Algebras project...\x1b[0m")
    
    # Detect languages before creating config
    detected_languages = config.detect_languages_from_files(verbose=verbose)
    
    # Check for required environment variables
    # Since algebras-ai is now the default provider, check for its API key
    if not os.environ.get("ALGEBRAS_API_KEY") and (provider is None or provider == "algebras-ai"):
        click.echo(f"{Fore.YELLOW}Warning: ALGEBRAS_API_KEY environment variable is not set.\x1b[0m")
        click.echo(f"Set it with: export ALGEBRAS_API_KEY=your_api_key")
    
    # Create config with detected languages. An existing one only gets new source files if the
    # commands find none with it: a project that already translates something must not change.
    refreshing = config.exists()
    if refreshing:
        unlisted = config.unlisted_source_files()
        backup_path = None
        if unlisted and not _finds_source_files(config):
            backup_path = config.add_source_files(unlisted)
    else:
        config.create_default()
    
    # Set the provider if specified
    if provider:
        config.load()
        if "api" not in config.data:
            config.data["api"] = {}
        
        if provider not in ["algebras-ai"]:
            click.echo(f"{Fore.RED}Invalid provider '{provider}'. Using default 'algebras-ai' instead.\x1b[0m")
        else:
            config.data["api"]["provider"] = provider
            
            # Check for required environment variables based on provider
            if provider == "algebras-ai" and not os.environ.get("ALGEBRAS_API_KEY"):
                click.echo(f"{Fore.YELLOW}Warning: ALGEBRAS_API_KEY environment variable is not set.\x1b[0m")
                click.echo(f"Set it with: export ALGEBRAS_API_KEY=your_api_key")
                
            click.echo(f"{Fore.GREEN}Using '{provider}' as the default provider.\x1b[0m")
        
        config.save()
    
    if not refreshing:
        click.echo(f"{Fore.GREEN}✓ Created configuration file: \x1b[0m{config.config_path}")
    elif backup_path:
        click.echo(f"{Fore.GREEN}✓ Updated configuration file: \x1b[0m{config.config_path}")
        click.echo("Added source files (your languages, settings and other mappings are unchanged):")
        for source_file in unlisted:
            click.echo(f"  - {source_file}")
        click.echo(f"Previous version saved as: {backup_path}")
    else:
        click.echo(f"{Fore.GREEN}✓ Configuration file is unchanged: \x1b[0m{config.config_path}")
        if unlisted:
            _print_unlisted(config, unlisted)
    
    # Load the config to get the detected languages
    config.load()
    languages = config.get_languages()
    provider_name = config.data.get("api", {}).get("provider", "algebras-ai")
    
    if len(languages) > 1:
        click.echo(f"\nYour Algebras project has been initialized with the following languages: {', '.join(languages)}")
        source_language = config.get_source_language()
        click.echo(f"Using {'English (en)' if source_language == 'en' else source_language} as the source language.")
    else:
        click.echo(f"\nYour Algebras project has been initialized with English as the default language.")
    
    click.echo(f"Using {provider_name} as the translation provider.")
    for source_file in config.get_source_files() or {}:
        ignored = config.suffix_outputs(source_file) if ".lproj/" in str(source_file) else []
        if ignored:
            click.echo(
                f"{Fore.YELLOW}Warning: iOS ignores {', '.join(ignored)}. "
                f"Each language needs its own folder, such as fr.lproj.\x1b[0m"
            )
    
    if not config.get_source_files():
        source_language = config.get_source_language()
        # Some formats (ARB, XLIFF, ...) are found when a command runs, without a mapping
        if not FileScanner(config=config).group_files_by_language().get(source_language):
            click.echo(f"\n{Fore.YELLOW}No source files detected yet.\x1b[0m")
            for line in create_source_file_advice(config, source_language):
                click.echo(line)
            click.echo("")
    
    click.echo(f"To add more languages, run: {Fore.BLUE}algebras add <language>\x1b[0m")
    click.echo(f"To check the status of your translations, run: {Fore.BLUE}algebras status\x1b[0m") 