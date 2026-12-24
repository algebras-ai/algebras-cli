"""
Configuration module for Algebras CLI
"""

import os
import re
import shutil
import yaml
import glob
import click
from colorama import Fore
from typing import List, Dict, Any, Optional, Tuple

from algebras.utils.path_utils import LOCALE_PLACEHOLDER, resolve_destination_path

# Folders whose subfolders are named after languages: locales/en/common.json
_LOCALE_FOLDERS = ("locales", "locale", "messages")
# en, pt-BR, zh_Hans
_LOCALE_CODE = re.compile(r"^[a-z]{2}(?:[-_][A-Za-z0-9]{2,8})*$")


class Config:
    """Configuration class for Algebras CLI."""
    
    CONFIG_FILE = ".algebras.config"
    
    def __init__(self, config_file_path: Optional[str] = None):
        """
        Initialize Config with optional custom config file path.
        
        Args:
            config_file_path: Optional path to config file. If None, uses default .algebras.config
        """
        if config_file_path is None:
            self.config_path = os.path.join(os.getcwd(), self.CONFIG_FILE)
        else:
            # Support both relative and absolute paths
            if os.path.isabs(config_file_path):
                self.config_path = config_file_path
            else:
                self.config_path = os.path.join(os.getcwd(), config_file_path)
        self.data = {}
    
    def exists(self) -> bool:
        """Check if the configuration file exists."""
        return os.path.exists(self.config_path)
    
    def load(self) -> Dict[str, Any]:
        """Load the configuration file."""
        if not self.exists():
            raise FileNotFoundError(f"Configuration file not found. Run 'algebras init' to create one.")
        
        with open(self.config_path, "r", encoding="utf-8") as f:
            self.data = yaml.safe_load(f) or {}
        
        return self.data
    
    def save(self) -> None:
        """Save the configuration file."""
        with open(self.config_path, "w", encoding="utf-8", newline="") as f:
            yaml.dump(self.data, f, default_flow_style=False, sort_keys=False)
    
    def detect_languages_from_files(self, verbose: bool = False) -> List[str]:
        """
        Detect languages from existing locale files.
        
        Args:
            verbose: Whether to print verbose debug information
            
        Returns:
            List of detected language codes
        """
        languages = set()
        languages.add("en")  # Always include English as default
        
        if verbose:
            click.echo(f"{Fore.BLUE}Detecting languages from files...{Fore.RESET}")
        
        # Check common locale file patterns
        patterns = [
            "src/locales/*.json",
            "locales/*.json",
            "src/i18n/*.json",
            "i18n/*.json",
            "translations/*.json",
            "src/translations/*.json",
            "locale/**/*.json",
            "src/locale/**/*.json",
            "messages/*.json",  # Add support for Next.js messages directory
            "src/messages/*.json",
            "app/messages/*.json",
            "**/messages/*.json"  # More recursive search for messages directory
        ]
        
        detected_files = []
        
        for pattern in patterns:
            files = glob.glob(pattern, recursive=True)
            for file_path in files:
                detected_files.append(file_path)
                # Extract language from filename patterns
                basename = os.path.basename(file_path)
                dirname = os.path.dirname(file_path)
                
                # Check for common language code patterns
                if basename in ["en.json", "fr.json", "es.json", "de.json", "ru.json", "ch.json", "ua.json"]:
                    # e.g. en.json -> en
                    lang_code = basename.split(".")[0]
                    languages.add(lang_code)
                    if verbose:
                        click.echo(f"  Detected language {lang_code} from file {file_path}")
                elif "." in basename:
                    name_parts = basename.split(".")
                    if len(name_parts) >= 3:  # e.g. messages.en.json
                        lang_code = name_parts[-2]
                        # Simple validation for common language codes
                        if len(lang_code) == 2:  # Most language codes are 2 chars
                            languages.add(lang_code)
                            if verbose:
                                click.echo(f"  Detected language {lang_code} from file {file_path}")
                
                # Check for language in directory path
                if "/locales/" in dirname or "\\locales\\" in dirname:
                    parts = dirname.split(os.path.sep)
                    for i, part in enumerate(parts):
                        if part == "locales" and i < len(parts) - 1:
                            lang_part = parts[i+1]
                            if len(lang_part) == 2:  # Most language codes are 2 chars
                                languages.add(lang_part)
                                if verbose:
                                    click.echo(f"  Detected language {lang_part} from directory structure in {file_path}")
                
                # Check for messages directory pattern (e.g., messages/en.json)
                if "/messages/" in dirname or "\\messages\\" in dirname or os.path.basename(dirname) == "messages":
                    # For files directly in a messages directory, the basename is likely the language code
                    if "." in basename:
                        lang_code = basename.split(".")[0]
                        # Basic validation: length is 2 or in known language codes
                        if len(lang_code) == 2 or lang_code in ["en", "es", "fr", "de", "zh", "ja", "ko", "ru", "pt", "it", "ar", "hi", "bn", "mn"]:
                            languages.add(lang_code)
                            if verbose:
                                click.echo(f"  Detected language {lang_code} from messages directory in {file_path}")
        
        if verbose:
            if detected_files:
                click.echo(f"{Fore.GREEN}Found {len(detected_files)} locale files:{Fore.RESET}")
                for file in detected_files[:10]:  # Show first 10 files
                    click.echo(f"  - {file}")
                if len(detected_files) > 10:
                    click.echo(f"  ... and {len(detected_files) - 10} more")
            else:
                click.echo(f"{Fore.YELLOW}No locale files found. Using default language (en).{Fore.RESET}")
            
            click.echo(f"{Fore.GREEN}Detected languages: {', '.join(sorted(list(languages)))}{Fore.RESET}")
        
        return sorted(list(languages))
    
    def create_default(self) -> None:
        """Create a default configuration file."""
        if self.exists():
            return
        
        # Detect languages from existing files
        detected_languages = self.detect_languages_from_files()
        
        # Make sure we have at least English
        if not detected_languages:
            detected_languages = ["en"]
        
        # Detect source files and create destination patterns. The first language is the source:
        # English if the project has English files, whatever other languages it has.
        source_files = self._detect_source_files("en")
        markers = [self._language_marker(path) for path in source_files]
        if any(marker is not None and marker[1] == "en" for marker in markers):
            detected_languages = ["en"] + [lang for lang in detected_languages if lang != "en"]
        elif detected_languages[0] != "en":
            source_files = self._detect_source_files(detected_languages[0])
        
        self.data = {
            "languages": detected_languages,
            "source_files": source_files,
            "api": {
                "provider": "algebras-ai",  # Default provider
                # Provider options include: "algebras-ai"
                "normalize_strings": True,  # Default to normalize escaped characters
            },
            "batch_size": 5,  # Default batch size
            "max_parallel_batches": 5  # Default max parallel batches
        }
        
        self.save()
    
    def _detect_source_files(self, source_language: str = "en") -> Dict[str, Dict[str, str]]:
        """Detect the source language's files and generate their destination patterns."""
        source_files = {}
        source_dir = glob.escape(source_language)
        
        # Common patterns to detect source files
        patterns = [
            "src/locales/*.json",
            "locales/*.json",
            f"src/locales/{source_dir}/*.json",
            f"locales/{source_dir}/*.json",
            "src/i18n/*.json",
            "i18n/*.json",
            "public/locales/*/*.json",
            "locale/*/*.po",
            "locales/*/*.po",
            "src/locale/*/*.po",
            "src/locales/*/*.po",
            "locale/*/LC_MESSAGES/*.po",
            "locales/*/LC_MESSAGES/*.po",
            "src/locale/*/LC_MESSAGES/*.po",
            "src/locales/*/LC_MESSAGES/*.po",
            "**/values/*.xml",
            "**/*.strings",
            "**/*.stringsdict"
        ]
        
        for pattern in patterns:
            for file_path in glob.glob(pattern, recursive=True):
                # Forward slashes on every OS, so the config is portable
                file_path = file_path.replace(os.sep, "/")
                if (
                    os.path.isfile(file_path)
                    and not self._is_translation(file_path, source_language)
                    and not self._is_suffix_output(file_path, source_language)
                ):
                    source_files[file_path] = {
                        "destination_path": self._destination_for(file_path, source_language)
                    }
        
        return source_files
    
    def _destination_for(self, file_path: str, source_language: str) -> str:
        """
        The generated destination pattern, except that a project which already has translations where
        older versions wrote them (locales/en.fr.json) keeps that path. Not for iOS, which ignores
        en.lproj/Localizable.fr.strings.
        """
        if ".lproj/" not in file_path and self.suffix_outputs(file_path):
            name, ext = os.path.splitext(file_path)
            return f"{name}.{LOCALE_PLACEHOLDER}{ext}"
        return self._generate_destination_pattern(file_path, source_language)
    
    @staticmethod
    def suffix_outputs(file_path: str) -> List[str]:
        """Existing files named like file_path plus a language: locales/en.json -> locales/en.fr.json"""
        name, ext = os.path.splitext(file_path)
        return sorted(
            path.replace(os.sep, "/")
            for path in glob.glob(f"{glob.escape(name)}.*{glob.escape(ext)}")
            if _LOCALE_CODE.match(path[len(name) + 1:-len(ext)])
        )
    
    def _is_suffix_output(self, file_path: str, source_language: str) -> bool:
        """True for locales/en.fr.json if locales/en.json exists: older versions wrote it from there."""
        name, ext = os.path.splitext(file_path)
        base, _, code = name.rpartition(".")
        if not base or not _LOCALE_CODE.match(code) or not os.path.isfile(base + ext):
            return False
        marker = self._language_marker(base + ext)
        return marker is not None and marker[1] in (source_language, "Base")
    
    @staticmethod
    def _language_marker(file_path: str) -> Optional[Tuple[int, str, str]]:
        """
        Where a path (with forward slashes) names its language: (index of the path segment,
        language, rest of the segment). None if it does not.
        
        locales/en/common.json -> (1, "en", ""), locales/en.json -> (1, "en", ".json"),
        App/en.lproj/Localizable.strings -> (1, "en", ".lproj")
        """
        parts = file_path.split("/")
        for i, part in enumerate(parts[:-1]):
            if part.endswith(".lproj"):
                return i, part[:-len(".lproj")], ".lproj"
            if part in _LOCALE_FOLDERS and i + 1 < len(parts) - 1 and _LOCALE_CODE.match(parts[i + 1]):
                return i + 1, parts[i + 1], ""
        stem, ext = os.path.splitext(parts[-1])
        if _LOCALE_CODE.match(stem):
            return len(parts) - 1, stem, ext
        return None
    
    def _is_translation(self, file_path: str, source_language: str) -> bool:
        """
        True if the file is another language's version of a source file: the same path exists for
        the source language. (Without that check, locales/ui.json would pass for a language.)
        """
        marker = self._language_marker(file_path)
        if marker is None:
            return False
        index, language, rest = marker
        if language == source_language:
            return False
        parts = file_path.split("/")
        candidates = [source_language]
        if rest == ".lproj" and language != "Base":
            candidates.append("Base")
        return any(
            os.path.isfile("/".join(parts[:index] + [candidate + rest] + parts[index + 1:]))
            for candidate in candidates
        )
    
    def _generate_destination_pattern(self, file_path: str, source_language: str = "en") -> str:
        """Generate the destination pattern for a source file. It always has the placeholder."""
        # Handle Android values structure
        if file_path.endswith('.xml'):
            path_parts = os.path.normpath(file_path).split(os.sep)
            for i, part in enumerate(path_parts):
                if part == "values" or part.startswith("values-"):
                    # Convert /values/ or /values-{lang}/ to /values-%algebras_locale_code%/
                    path_parts[i] = f"values-{LOCALE_PLACEHOLDER}"
                    return os.path.join(*path_parts)
        
        file_path = file_path.replace("\\", "/")
        marker = self._language_marker(file_path)
        if marker is not None:
            index, language, rest = marker
            parts = file_path.split("/")
            # A file name only counts as a language if it is the source language (not ui.json)
            if index < len(parts) - 1 or language == source_language:
                parts[index] = LOCALE_PLACEHOLDER + rest
                return "/".join(parts)
        
        # Default: add language suffix to filename
        name, ext = os.path.splitext(file_path)
        return f"{name}.{LOCALE_PLACEHOLDER}{ext}"
    
    def backup(self) -> str:
        """Copy the configuration file next to itself, never over an earlier backup."""
        backup_path = f"{self.config_path}.bak"
        number = 1
        while os.path.exists(backup_path):
            backup_path = f"{self.config_path}.bak.{number}"
            number += 1
        shutil.copy2(self.config_path, backup_path)
        return backup_path
    
    def unlisted_source_files(self) -> Dict[str, Dict[str, str]]:
        """
        Detected source files that the configuration does not list, with their mappings. Files that
        an existing mapping writes to are not source files.
        """
        self.load()
        known = set()
        for source_file, source_config in (self.data.get("source_files") or {}).items():
            known.add(os.path.normpath(source_file))
            pattern = (source_config or {}).get("destination_path", "")
            for language in self.get_languages():
                known.add(os.path.normpath(resolve_destination_path(pattern, language, self)))
        return {
            path: source_config
            for path, source_config in self._detect_source_files(self.get_source_language()).items()
            if os.path.normpath(path) not in known
        }
    
    def add_source_files(self, source_files: Dict[str, Dict[str, str]]) -> str:
        """Add mappings, keep everything else. Returns the path of the backup made before that."""
        backup_path = self.backup()
        self.data["source_files"] = {**(self.data.get("source_files") or {}), **source_files}
        self.save()
        return backup_path
    
    def get_languages(self) -> List[str]:
        """Get the list of languages."""
        if not self.data:
            if not self.exists():
                return []
            self.load()
        
        languages_raw = self.data.get("languages", [])
        if not languages_raw:
            return []
        
        # Parse languages - support both simple strings and mappings
        languages = []
        for item in languages_raw:
            if isinstance(item, str):
                # Simple string format: "en"
                languages.append(item)
            elif isinstance(item, dict):
                # Mapping format: {"es": "es%sda"}
                # Extract the key as the language code
                languages.extend(item.keys())
            else:
                # Skip invalid entries
                continue
        
        return languages
    
    def get_locale_mapping(self) -> Dict[str, str]:
        """
        Get the mapping of language codes to destination path values.
        
        Returns:
            Dictionary mapping language codes to their destination path values.
            If a language has no mapping, it maps to itself.
        """
        if not self.data:
            if not self.exists():
                return {}
            self.load()
        
        languages_raw = self.data.get("languages", [])
        if not languages_raw:
            return {}
        
        mapping = {}
        for item in languages_raw:
            if isinstance(item, str):
                # Simple string format: "en" -> maps to itself
                mapping[item] = item
            elif isinstance(item, dict):
                # Mapping format: {"es": "es%sda"}
                for lang_code, mapped_value in item.items():
                    mapping[lang_code] = mapped_value
        
        return mapping
    
    def get_destination_locale_code(self, lang_code: str) -> str:
        """
        Get the destination locale code for a given language code.
        If a mapping exists, returns the mapped value; otherwise returns the original code.
        
        Args:
            lang_code: The language code (e.g., "es")
            
        Returns:
            The mapped destination locale code (e.g., "es%sda") or the original code if no mapping exists
        """
        mapping = self.get_locale_mapping()
        return mapping.get(lang_code, lang_code)
    
    def get_language_code_from_destination(self, destination_value: str) -> Optional[str]:
        """
        Reverse lookup: given a destination locale code value, find the original language code.
        This is useful when scanning files that have mapped values in their paths.
        
        Args:
            destination_value: The destination locale code value (e.g., "b+uz+Cyrl")
            
        Returns:
            The original language code (e.g., "uz_Cyrl") if found, None otherwise
        """
        mapping = self.get_locale_mapping()
        # Create reverse mapping: destination_value -> lang_code
        reverse_mapping = {v: k for k, v in mapping.items()}
        return reverse_mapping.get(destination_value, None)
    
    def get_source_language(self) -> str:
        """Get the source language. Defaults to the first language in the list if not specified."""
        if not self.data:
            if not self.exists():
                return "en"
            self.load()
        
        # Explicitly check for source_language in the config and prioritize it
        if "source_language" in self.data:
            return self.data["source_language"]
            
        # If no explicit source_language, return the first language or default to "en"
        languages = self.get_languages()
        return languages[0] if languages else "en"
    
    def add_language(self, language: str) -> None:
        """Add a new language to the configuration."""
        if not self.data:
            self.load()
        
        # Check if language already exists
        existing_languages = self.get_languages()
        if language in existing_languages:
            return
        
        # Get the raw languages list to preserve format (simple strings vs mappings)
        languages_raw = self.data.get("languages", [])
        
        # Add as a simple string (no mapping)
        languages_raw.append(language)
        self.data["languages"] = languages_raw
        self.save()
    
    def get_source_files(self) -> Dict[str, Dict[str, str]]:
        """Get the source files configuration."""
        if not self.data:
            if not self.exists():
                return {}
            self.load()
        return self.data.get("source_files", {})
    
    def get_path_rules(self) -> List[str]:
        """Get the list of path rules (deprecated)."""
        if not self.data:
            if not self.exists():
                return []
            self.load()
        return self.data.get("path_rules", [])
    
    def get_api_config(self) -> Dict[str, str]:
        """Get the API configuration."""
        if not self.data:
            if not self.exists():
                return {}
            self.load()
        
        return self.data.get("api", {})
    
    def has_setting(self, key: str) -> bool:
        """Check if a setting exists in the configuration."""
        if not self.data:
            if not self.exists():
                return False
            self.load()
        
        return key in self.data
    
    def get_setting(self, key: str, default: Any = None) -> Any:
        """Get a setting from the configuration. Supports dot notation for nested keys."""
        if not self.data:
            if not self.exists():
                return default
            self.load()
        
        # Handle nested keys using dot notation
        if "." in key:
            keys = key.split(".")
            current = self.data
            for k in keys:
                if isinstance(current, dict) and k in current:
                    current = current[k]
                else:
                    return default
            return current
        
        return self.data.get(key, default)
    
    def set_setting(self, key: str, value: Any) -> None:
        """Set a setting in the configuration. Supports dot notation for nested keys."""
        if not self.data:
            self.load()
        
        # Handle nested keys using dot notation
        if "." in key:
            keys = key.split(".")
            current = self.data
            
            # Navigate to the parent of the final key, creating nested dicts as needed
            for k in keys[:-1]:
                if k not in current or not isinstance(current[k], dict):
                    current[k] = {}
                current = current[k]
            
            # Set the final key
            current[keys[-1]] = value
        else:
            self.data[key] = value
        
        self.save()
    
    def check_deprecated_format(self) -> bool:
        """Check if the configuration uses the deprecated path_rules format."""
        if not self.data:
            if not self.exists():
                return False
            self.load()
        
        # Check if path_rules field exists (even if empty)
        return "path_rules" in self.data
    
    def get_base_url(self) -> str:
        """Get the Algebras AI API base URL from environment variable or default."""
        base_url = os.environ.get("ALGEBRAS_BASE_URL", "https://platform.algebras.ai")
        # Strip trailing slashes for consistency
        return base_url.rstrip("/") 