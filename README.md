# Algebras CLI

[![PyPI version](https://badge.fury.io/py/algebras-cli.svg)](https://badge.fury.io/py/algebras-cli)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python Tests](https://github.com/algebras-ai/algebras-cli/actions/workflows/python-tests.yml/badge.svg)](https://github.com/algebras-ai/algebras-cli/actions/workflows/python-tests.yml)
[![codecov](https://codecov.io/gh/algebras-ai/algebras-cli/branch/main/graph/badge.svg)](https://codecov.io/gh/algebras-ai/algebras-cli)

## Supported Frameworks

[![Next.js](https://img.shields.io/badge/Next.js-000000?style=flat&logo=next.js&logoColor=white)](https://nextjs.org/)
[![React](https://img.shields.io/badge/React-20232A?style=flat&logo=react&logoColor=61DAFB)](https://reactjs.org/)
[![Vue.js](https://img.shields.io/badge/Vue.js-4FC08D?style=flat&logo=vue.js&logoColor=white)](https://vuejs.org/)
[![Svelte](https://img.shields.io/badge/Svelte-FF3E00?style=flat&logo=svelte&logoColor=white)](https://svelte.dev/)
[![Flutter](https://img.shields.io/badge/Flutter-02569B?style=flat&logo=flutter&logoColor=white)](https://flutter.dev/)
[![Angular](https://img.shields.io/badge/Angular-DD0031?style=flat&logo=angular&logoColor=white)](https://angular.io/)
[![Django](https://img.shields.io/badge/Django-092E20?style=flat&logo=django&logoColor=white)](https://djangoproject.com/)
[![Flask](https://img.shields.io/badge/Flask-000000?style=flat&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Android](https://img.shields.io/badge/Android-3DDC84?style=flat&logo=android&logoColor=white)](https://developer.android.com/)
[![iOS](https://img.shields.io/badge/iOS-000000?style=flat&logo=ios&logoColor=white)](https://developer.apple.com/ios/)
[![Java](https://img.shields.io/badge/Java-ED8B00?style=flat&logo=java&logoColor=white)](https://www.java.com/)
[![Spring](https://img.shields.io/badge/Spring-6DB33F?style=flat&logo=spring&logoColor=white)](https://spring.io/)
[![Rails](https://img.shields.io/badge/Rails-CC0000?style=flat&logo=ruby-on-rails&logoColor=white)](https://rubyonrails.org/)
[![Nuxt.js](https://img.shields.io/badge/Nuxt.js-00C58E?style=flat&logo=nuxt.js&logoColor=white)](https://nuxtjs.org/)
[![SvelteKit](https://img.shields.io/badge/SvelteKit-FF3E00?style=flat&logo=svelte&logoColor=white)](https://kit.svelte.dev/)
[![Gatsby](https://img.shields.io/badge/Gatsby-663399?style=flat&logo=gatsby&logoColor=white)](https://www.gatsbyjs.com/)
[![WordPress](https://img.shields.io/badge/WordPress-21759B?style=flat&logo=wordpress&logoColor=white)](https://wordpress.org/)


> Powerful AI-driven localization tool for your applications

![Algebras CLI Demo](imgs/demo-font-size-30.gif)

## Overview

Algebras CLI is a Python package that simplifies application localization by tracking translation status and automating updates. Powered by AI, it helps you manage translations across multiple languages with minimal effort.

## Supported File Formats

Algebras CLI supports a wide range of localization file formats:

[![JSON](https://img.shields.io/badge/JSON-000000?style=flat&logo=json&logoColor=white)](https://www.json.org/) [![YAML](https://img.shields.io/badge/YAML-CB171E?style=flat&logo=yaml&logoColor=white)](https://yaml.org/) [![TypeScript](https://img.shields.io/badge/TypeScript-007ACC?style=flat&logo=typescript&logoColor=white)](https://www.typescriptlang.org/) [![XML](https://img.shields.io/badge/XML-FF6600?style=flat&logo=xml&logoColor=white)](https://www.w3.org/XML/) [![HTML](https://img.shields.io/badge/HTML-E34F26?style=flat&logo=html5&logoColor=white)](https://developer.mozilla.org/en-US/docs/Web/HTML) [![CSV](https://img.shields.io/badge/CSV-239120?style=flat&logo=csv&logoColor=white)](https://en.wikipedia.org/wiki/Comma-separated_values) [![Excel](https://img.shields.io/badge/Excel-217346?style=flat&logo=microsoft-excel&logoColor=white)](https://www.microsoft.com/en-us/microsoft-365/excel)

- **JSON** (`.json`) - Common for web applications (Next.js, React, etc.)
- **YAML/YML** (`.yaml`, `.yml`) - Alternative format for configuration files
- **TypeScript** (`.ts`) - TypeScript translation files
- **Android XML** (`.xml`) - Android string resources in `values/` directories
- **iOS Strings** (`.strings`) - iOS localization files
- **iOS StringsDict** (`.stringsdict`) - iOS pluralization files
- **Gettext** (`.po`) - GNU gettext files (Django, etc.)
- **HTML** (`.html`) - HTML files with translatable content
- **Flutter ARB** (`.arb`) - Application Resource Bundle for Flutter apps
- **XLIFF** (`.xlf`, `.xliff`) - XML Localization Interchange File Format
- **Java Properties** (`.properties`) - Java ResourceBundle property files
- **CSV** (`.csv`) - Comma-separated values for multi-language translations
- **XLSX** (`.xlsx`) - Excel files for multi-language translations

## Format Guides

Comprehensive guides for each supported file format with detailed usage examples, best practices, and configuration instructions:

### Web/General Formats
[![JSON](https://img.shields.io/badge/JSON-000000?style=flat&logo=json&logoColor=white)](https://www.json.org/) [![YAML](https://img.shields.io/badge/YAML-CB171E?style=flat&logo=yaml&logoColor=white)](https://yaml.org/) [![TypeScript](https://img.shields.io/badge/TypeScript-007ACC?style=flat&logo=typescript&logoColor=white)](https://www.typescriptlang.org/) [![HTML](https://img.shields.io/badge/HTML-E34F26?style=flat&logo=html5&logoColor=white)](https://developer.mozilla.org/en-US/docs/Web/HTML)

- **[JSON Format Guide](docs/formats/JSON.md)** - JSON localization files (Next.js, React, Vue)
- **[YAML Format Guide](docs/formats/YAML.md)** - YAML/YML configuration files
- **[TypeScript Format Guide](docs/formats/TypeScript.md)** - TypeScript translation files
- **[HTML Format Guide](docs/formats/HTML.md)** - HTML files with translatable content

### Mobile Formats
[![Android](https://img.shields.io/badge/Android-3DDC84?style=flat&logo=android&logoColor=white)](https://developer.android.com/) [![iOS](https://img.shields.io/badge/iOS-000000?style=flat&logo=ios&logoColor=white)](https://developer.apple.com/ios/) [![Flutter](https://img.shields.io/badge/Flutter-02569B?style=flat&logo=flutter&logoColor=white)](https://flutter.dev/)

- **[Android XML Format Guide](docs/formats/Android-XML.md)** - Android string resources (values directories)
- **[iOS Strings Format Guide](docs/formats/iOS-Strings.md)** - iOS .strings files
- **[iOS StringsDict Format Guide](docs/formats/iOS-StringsDict.md)** - iOS pluralization files
- **[Flutter ARB Format Guide](docs/formats/Flutter-ARB.md)** - Application Resource Bundle for Flutter

### Enterprise/Framework Formats
[![Django](https://img.shields.io/badge/Django-092E20?style=flat&logo=django&logoColor=white)](https://djangoproject.com/) [![Angular](https://img.shields.io/badge/Angular-DD0031?style=flat&logo=angular&logoColor=white)](https://angular.io/) [![Java](https://img.shields.io/badge/Java-ED8B00?style=flat&logo=java&logoColor=white)](https://www.java.com/)

- **[Gettext PO Format Guide](docs/formats/Gettext-PO.md)** - GNU gettext files (Django, Flask, Rails)
- **[XLIFF Format Guide](docs/formats/XLIFF.md)** - XML Localization Interchange File Format (Angular)
- **[Java Properties Format Guide](docs/formats/Java-Properties.md)** - Java ResourceBundle property files

### Multi-Language Formats
[![CSV](https://img.shields.io/badge/CSV-239120?style=flat&logo=csv&logoColor=white)](https://en.wikipedia.org/wiki/Comma-separated_values) [![Excel](https://img.shields.io/badge/Excel-217346?style=flat&logo=microsoft-excel&logoColor=white)](https://www.microsoft.com/en-us/microsoft-365/excel)

- **[CSV Format Guide](docs/formats/CSV.md)** - Comma-separated values for translations
- **[XLSX Format Guide](docs/formats/XLSX.md)** - Excel files for translations

## Installation

### Prerequisites

- Python 3.7 or higher
- Git (the CLI is installed from its GitHub repository)

### Installation Methods

> **Debian/Ubuntu, Arch and Homebrew users:** don't install with plain `pip install`. On Debian/Ubuntu (Python 3.11+), Arch, and Homebrew Python, the system Python is "externally managed" ([PEP 668](https://peps.python.org/pep-0668/)) and pip refuses with `error: externally-managed-environment`. Use pipx or a virtual environment instead.

#### Using pipx (Recommended)

[pipx](https://pipx.pypa.io/) installs Python applications in isolated environments, preventing dependency conflicts with other Python packages. This is the recommended installation method and works on every platform.

**1. Install pipx:**

```bash
# Debian/Ubuntu
sudo apt update
sudo apt install pipx

# Fedora
sudo dnf install pipx

# Arch
sudo pacman -S python-pipx

# macOS (Homebrew)
brew install pipx
```

For Windows, see [Windows Installation](#windows-installation).

**2. Add pipx's app directory to your PATH:**

```bash
pipx ensurepath
```

**3. Install Algebras CLI:**

```bash
pipx install git+https://github.com/algebras-ai/algebras-cli.git
```

**4. Open a new terminal** so the PATH change takes effect, then check the install:

```bash
algebras --version
```

**Upgrade Algebras CLI:**

```bash
pipx upgrade algebras-cli
```

#### Using a virtual environment

If you'd rather not use pipx, install into a virtual environment:

```bash
# Debian/Ubuntu only: venv support is a separate package
sudo apt install python3-venv

python3 -m venv ~/.venvs/algebras
source ~/.venvs/algebras/bin/activate
pip install git+https://github.com/algebras-ai/algebras-cli.git
```

The `algebras` command is available only while the environment is active. In each new terminal, run `source ~/.venvs/algebras/bin/activate` first.

**Upgrade Algebras CLI:**

```bash
source ~/.venvs/algebras/bin/activate
pip install --upgrade git+https://github.com/algebras-ai/algebras-cli.git
```

#### Using pip

Only use plain pip where the Python installation isn't externally managed: Windows, the python.org installer on macOS, Fedora, or older Linux distributions such as Ubuntu 22.04.

```bash
pip install git+https://github.com/algebras-ai/algebras-cli.git
```

To upgrade:

```bash
pip install --upgrade git+https://github.com/algebras-ai/algebras-cli.git
```

### Windows Installation

#### Installing pipx on Windows

You can install pipx on Windows using several methods:

**Option 1: Using pip**
```powershell
# In PowerShell or Command Prompt
python -m pip install --user pipx
python -m pipx ensurepath
```

`pipx` isn't on your PATH until you open a new terminal, so run `ensurepath` through `python -m`.

**Option 2: Using winget**
```powershell
winget install pipx
```

**Option 3: Using Chocolatey**
```powershell
choco install pipx
```

After installing pipx, restart your terminal or run `pipx ensurepath` to add pipx to your PATH.

**Install Algebras CLI with pipx:**
```powershell
pipx install git+https://github.com/algebras-ai/algebras-cli.git
```

#### Setting Environment Variables on Windows

To set the `ALGEBRAS_API_KEY` environment variable on Windows:

**PowerShell (Current Session):**
```powershell
$env:ALGEBRAS_API_KEY="your_api_key_here"
```

**PowerShell (Permanent - User Level):**
```powershell
[System.Environment]::SetEnvironmentVariable('ALGEBRAS_API_KEY', 'your_api_key_here', 'User')
```

**Command Prompt (Current Session):**
```cmd
set ALGEBRAS_API_KEY=your_api_key_here
```

**Command Prompt (Permanent - User Level):**
```cmd
setx ALGEBRAS_API_KEY "your_api_key_here"
```

**Note:** After setting environment variables permanently, you may need to restart your terminal or log out and log back in for the changes to take effect.

#### Windows Path Considerations

- The cache location `~/.algebras.cache` resolves to `%USERPROFILE%\.algebras.cache` on Windows
- File paths in `.algebras.config` can use both forward slashes (`/`) and backslashes (`\`) on Windows
- If you encounter path-related issues, use forward slashes or raw strings in your configuration

## Quick Start

1. **Create a source file** (skip this if your app already has one):
   A source file holds your app's original texts, usually in English. The CLI translates it into
   other languages; `algebras init` does not create it. For example, save this as
   `src/locales/en/common.json`:
   ```json
   {"greeting": "Hello", "farewell": "Goodbye"}
   ```

2. **Initialize your project:**
   ```bash
   algebras init
   ```
   This writes `.algebras.config` and lists the source files it detected there. The example file is
   detected automatically. If yours is not, add it under `source_files`:
   ```yaml
   source_files:
     "src/locales/en/common.json":
       destination_path: "src/locales/%algebras_locale_code%/common.json"
   ```

3. **Add languages:**
   ```bash
   algebras add fr es de
   ```

4. **Translate** (needs [`ALGEBRAS_API_KEY`](#environment-variables)):
   ```bash
   algebras translate
   ```
   The translations are written next to the source: `src/locales/fr/common.json`,
   `src/locales/es/common.json` and `src/locales/de/common.json`.

## Usage

### Initialize a new Algebras project

```bash
# Basic initialization
algebras init

# Check an existing config. If none of its source files exist, detected ones are added
# (everything else is kept; the previous version is saved as .algebras.config.bak).
# Otherwise nothing changes, and detected files that are not listed are shown.
algebras init --force

# Verbose output with locale detection details
algebras init --verbose

# Set default provider during initialization
algebras init --provider algebras-ai
```

### Add languages to your application

```bash
# Add one language
algebras add <language>

# Add several languages at once
algebras add es fr de
```

### Translate your application

```bash
# Translate all languages
algebras translate

# Translate specific language
algebras translate --language fr

# Force translation even if files are up to date
algebras translate --force

# Retranslate only specific keys (repeat --force; a key may contain commas)
algebras translate --force login.title --force "Hello, %(name)s, welcome"

# The comma-separated form still works (a value that is itself a key is never split)
algebras translate --force "login.title,nav.home"

# Only translate missing keys
algebras translate --only-missing

# UI-safe translations (won't exceed original text length)
algebras translate --ui-safe

# Verbose output
algebras translate --verbose

# Use specific glossary
algebras translate --glossary-id your-glossary-id

# Use custom prompt from file
algebras translate --prompt-file custom-prompt.txt

# Regenerate files from scratch instead of updating in-place
algebras translate --regenerate-from-scratch

# Performance tuning
algebras translate --batch-size 10 --max-parallel-batches 3
```

`translate` and `update` translate every file even when one of them fails (an unreadable or
invalid source file is reported with the reason; add `--verbose` for the traceback). The run
ends with a summary line such as `12 files OK, 1 files failed, 3 keys left out`, and exits with:

| Exit code | Meaning |
|-----------|---------|
| `0` | Everything was translated. |
| `1` | Errors: a file failed (or none of its keys could be translated), no source files were found, or the run could not proceed. |
| `2` | Completed, but some keys were left out (placeholders rejected or API batches failed). They are retried on the next run. |

Language codes are sent to the API in full BCP-47 form (`uz-Cyrl`, `pt-BR`). If the platform
answers that a code is not supported, the CLI says so once per language and leaves those keys
out. Map it to a supported code with the locale mapping (see [Locale Code Mapping](#locale-code-mapping)):
`languages: [en, {pt: pt-BR}]` translates with `pt` and still writes the `pt-BR` files. Or ask support.

### Use Custom Configuration Files

You can specify a custom configuration file for different translation workflows:

```bash
# Use a custom config file for specific source language
algebras -f .algebras-zh_Hans.config translate --language ja

# Use a custom config file for different source language
algebras -f .algebras-en.config translate --language es

# Apply to all commands
algebras -f .algebras-custom.config status
algebras -f .algebras-custom.config update
algebras -f .algebras-custom.config add de

# Default behavior (uses .algebras.config)
algebras translate
```

This feature enables you to maintain multiple source languages without recreating configuration files. For example:

- `.algebras.config` - Default config for `en → es, de, ru`
- `.algebras-zh_Hans.config` - Config for `zh_Hans → kr, ja`

### Choose the platform project

Every request the CLI sends to the Algebras platform is recorded in a project. Without a project set, the platform uses your organization's default project. To record translations, glossaries and history in another project, pass its id with the global `--project` option or set `ALGEBRAS_PROJECT_ID`:

```bash
algebras --project <project-id> translate
# or
export ALGEBRAS_PROJECT_ID=<project-id>
algebras translate
```

The CLI sends the id in the `X-Project-Id` header. An id that is unknown, deleted or belongs to another organization fails with `404 project_not_found`; a malformed id fails with `400 invalid_project_id`.

### Update your translations

```bash
# Update missing keys only (default)
algebras update

# Update specific language
algebras update --language fr

# Translate entire file (not just missing keys)
algebras update --full

# Only translate missing keys
algebras update --only-missing

# UI-safe translations
algebras update --ui-safe

# Verbose output
algebras update --verbose
```

### Run CI checks for translations

```bash
# Check all languages
algebras ci

# Check specific language
algebras ci --language fr

# Only check for missing keys (skip git validation)
algebras ci --only-missing

# Verbose output
algebras ci --verbose
```

### Review your translations

```bash
# Review all languages
algebras review

# Review specific language
algebras review --language fr
```

### Validate translation quality

```bash
# Check all languages
algebras healthcheck

# Check specific language
algebras healthcheck --language fr

# Verbose output with detailed information
algebras healthcheck --verbose

# Output results in JSON format
algebras healthcheck --format json

# Combine options
algebras healthcheck --language fr --verbose
```

**Note:** The healthcheck command validates translation quality by checking formatting, placeholders, and tags. It returns exit code 0 if no errors are found, or 1 if errors are detected (useful for CI/CD pipelines).

### Check and fix placeholders

Placeholders (`%s`, `%1$d`, `%@`, `{name}`, `{{name}}`, `<b>` …) are protected during translation: the
model only sees opaque tokens, and a translation that loses or changes one is retried once, then left
untranslated instead of being written damaged. To check files that were translated earlier:

```bash
# Report lost, extra or damaged placeholders (exit code 1 if any)
algebras placeholders

# Only some languages
algebras placeholders -l uz -l ru

# Preview the automatic fixes (e.g. "%1$с" → "%1$s", "{{ имя }}" → "{{name}}")
algebras placeholders --fix --dry-run

# Apply them; retranslate what cannot be fixed automatically
algebras placeholders --fix --retranslate

# JSON report for CI
algebras placeholders --format json
```

Exit codes: 0 = no issues (or all fixed), 1 = issues found, 2 = issues left after `--fix`.
To choose which placeholder syntaxes apply to a file, add `placeholders` to its entry in `source_files`,
e.g. `"placeholders": ["printf", "xml_tag"]`.

### Check the status of your translations

```bash
# Check all languages
algebras status

# Check specific language
algebras status --language fr
```

### Configure settings for your Algebras project

```bash
# View current configuration
algebras configure

# Set Algebras AI as the provider
algebras configure --provider algebras-ai

# Set batch size for translation processing
algebras configure --batch-size 10

# Set maximum parallel batches
algebras configure --max-parallel-batches 3

# Set glossary ID for translations
algebras configure --glossary-id your-glossary-id

# Set default prompt for translations
algebras configure --prompt "Translate the following text to {target_language}"

# Enable/disable string normalization
algebras configure --normalize-strings true
```

### Manage glossaries

Only **approved** glossary terms are used in translation. `glossary push` approves the file's terms, so a glossary you import is used right away. Pass `--no-approve` to keep the terms as **candidates** and review them first (in the platform or with `algebras glossary approve`).

```bash
# Create a glossary from your CSV/TSV/XLSX file (its terms are approved)
algebras glossary push glossary.csv --name "My Glossary"

# Add the file's terms to an existing glossary
# (terms the glossary already has are skipped; their candidates are approved)
algebras glossary push glossary.csv --glossary-id your-glossary-id

# Upload as candidates, to review before translation uses them
algebras glossary push glossary.csv --glossary-id your-glossary-id --no-approve

# See how many terms are approved and how many are candidates
algebras glossary status your-glossary-id

# Approve every candidate term, or specific ones
algebras glossary approve your-glossary-id --all
algebras glossary approve your-glossary-id --term-id term-id-1 --term-id term-id-2

# Upload options
algebras glossary push glossary.xlsx --name "My Glossary" --batch-size 50
algebras glossary push glossary.csv --name "My Glossary" --rows-ids "1,2,3,4,5"
algebras glossary push glossary.csv --name "My Glossary" --max-length 100
algebras glossary push glossary.csv --name "My Glossary" --debug
```

Terms are approved up to 500 per request. `algebras translate` warns when its glossary has no approved terms.

**Note:** Source file mappings are now configured directly in the `.algebras.config` file. `algebras init --force` shows mappings for detected files that are not listed there.

## Advanced Features

[![AI](https://img.shields.io/badge/AI-FF6B6B?style=flat&logo=openai&logoColor=white)](https://openai.com/) [![Translation](https://img.shields.io/badge/Translation-4ECDC4?style=flat&logo=google-translate&logoColor=white)](https://translate.google.com/) [![Git](https://img.shields.io/badge/Git-F05032?style=flat&logo=git&logoColor=white)](https://git-scm.com/) [![CI/CD](https://img.shields.io/badge/CI/CD-2088FF?style=flat&logo=github-actions&logoColor=white)](https://github.com/features/actions)

### UI-Safe Translations

The `--ui-safe` flag ensures that translations won't exceed the original text length, which is crucial for maintaining consistent UI layouts:

```bash
algebras translate --ui-safe
algebras update --ui-safe
```

### Custom Translation Prompts

You can provide custom prompts for more specific translation requirements:

```bash
# Use a custom prompt file
algebras translate --prompt-file custom-prompt.txt

# Set a default prompt in configuration
algebras configure --prompt "Translate to {target_language} maintaining a professional tone"
```

### Glossary Management

Algebras CLI supports glossary management for consistent terminology:

1. **Upload glossaries** from CSV, TSV or XLSX files, into a new glossary or an existing one
2. **Approve terms**: only approved terms are used in translation (`push` approves the file's terms; `glossary approve` approves candidates)
3. **Use glossaries** in translations with `--glossary-id`
4. **Configure default glossary** in settings

### Git Integration

Algebras CLI automatically tracks translation changes using Git:

- **Detects outdated keys** by comparing modification times
- **Validates translations** against source file changes
- **Skips git validation** when using `--only-missing` flag
- **CI-friendly** with the `algebras ci` command

### Translation Caching

Algebras CLI automatically caches translations to avoid duplicate API calls:

- **Cache location**: `~/.algebras.cache` (user's home directory)
- **Automatic caching**: All successful translations are cached automatically
- **Cache hits**: Previously translated strings are retrieved from cache instantly
- **Cache persistence**: Cache persists between CLI runs
- **Cache size**: Limited to approximately 10MB to manage memory usage

The cache key includes:
- Source text
- Source language
- Target language
- UI-safe flag
- Custom prompt (if provided)

This means the same translation request will use the cache, saving API calls and improving performance.

### Batch Processing

Optimize translation performance with batch processing:

```bash
# Adjust batch size (default: 20)
algebras translate --batch-size 10

# Control parallel batches (default: 5)
algebras translate --max-parallel-batches 3

# Configure defaults
algebras configure --batch-size 10 --max-parallel-batches 3
```

By default, each batch is translated asynchronously: the CLI submits the batch and polls for the result, which avoids client-side timeouts on large or slow batches. Use `--sync-batch` to fall back to the older, blocking batch endpoint instead:

```bash
algebras translate --sync-batch
```

### String Normalization

Control how strings are processed before translation:

```bash
# Enable string normalization (removes escaped characters like \')
algebras configure --normalize-strings true

# Disable string normalization (preserve all characters)
algebras configure --normalize-strings false
```

### In-Place Updates vs. Regenerate from Scratch

By default, when a target file exists, Algebras CLI updates keys in-place, preserving:
- File structure and formatting
- Comments and metadata
- Element order
- HTML entities (like `&#160;`)

When a target file doesn't exist, it's created from scratch.

Use `--regenerate-from-scratch` to force regeneration even when target files exist:

```bash
# Update in-place (default behavior when target file exists)
algebras translate --only-missing

# Force regenerate from scratch
algebras translate --only-missing --regenerate-from-scratch
```

**Supported formats for in-place updates:**
- ✅ Android XML (`.xml`)
- ✅ Gettext PO (`.po`)
- ⚠️ Other formats: Show warning and fall back to regeneration

**When to use each mode:**
- **In-place updates** (default): Preserves your file structure, comments, and formatting. Best for maintaining existing translation files.
- **Regenerate from scratch**: Useful when you want to normalize file structure or when you've made manual changes that need to be reset.

### Error Handling & Reliability

Algebras CLI includes robust error handling and reliability features to ensure smooth translation operations:

#### Automatic Retry Logic

The CLI automatically handles rate limit (429) and server (500) errors with intelligent retry logic:

- **Exponential backoff**: Retries use exponential backoff with jitter to prevent thundering herd problems
- **Coordinated retries**: When multiple parallel batches encounter rate limits, retries are coordinated across all batches to avoid overwhelming the API
- **Automatic recovery**: Up to 5 retry attempts with increasing wait times between attempts
- **Smart backoff**: When multiple consecutive 429 errors occur, the backoff time increases more aggressively

#### Rate Limiting

Built-in rate limiting ensures compliance with API limits:

- **30 requests per minute**: Automatic rate limiting with a sliding window approach
- **Request tracking**: Tracks requests in the last 60 seconds to enforce limits
- **Automatic throttling**: Automatically waits when approaching rate limits
- **Parallel batch coordination**: Shared rate limiting state ensures all parallel batches respect the limit

#### Empty String Handling

Empty strings are handled intelligently to avoid unnecessary API calls and improve accuracy:

- **Automatic filtering**: Empty or whitespace-only strings are automatically filtered out before API calls
- **Status counting**: Empty strings are properly counted as translated if the source is also empty
- **Improved accuracy**: Translation status reporting now correctly handles empty string scenarios

## Configuration

[![YAML](https://img.shields.io/badge/YAML-CB171E?style=flat&logo=yaml&logoColor=white)](https://yaml.org/) [![JSON](https://img.shields.io/badge/JSON-000000?style=flat&logo=json&logoColor=white)](https://www.json.org/) [![Environment](https://img.shields.io/badge/Environment-4CAF50?style=flat&logo=environment&logoColor=white)](https://en.wikipedia.org/wiki/Environment_variable)

### .algebras.config

The `.algebras.config` file is used to configure the Algebras CLI. It contains the following sections:

- `languages`: List of languages to translate the application into.
- `source_files`: Explicit mappings of source files to destination patterns using `%algebras_locale_code%` placeholder.
- `api`: API configuration for translation providers:
  - `provider`: The translation provider to use. Supported values:
    - `algebras-ai`: (Default) Use Algebras AI translation API (requires `ALGEBRAS_API_KEY` environment variable)
  - `model`: The model to use (for Algebras AI provider)
- `xlf`: XLIFF-specific configuration:
  - `default_target_state`: Default state attribute to add to `<target>` elements for newly translated keys (default: `"translated"`). Common values: `"translated"`, `"needs-review-translation"`, `"needs-review"`, `"final"`, etc.

### Source Files Configuration

The new `source_files` configuration allows you to explicitly specify how source files should be mapped to destination files for different languages. This replaces the previous glob-based `path_rules` system.

#### Configuration Format

```yaml
source_files:
  "src/locales/en/common.json":
    destination_path: "src/locales/%algebras_locale_code%/common.json"
  "public/locales/en/translation.json":
    destination_path: "public/locales/%algebras_locale_code%/translation.json"
  "locale/en/LC_MESSAGES/django.po":
    destination_path: "locale/%algebras_locale_code%/LC_MESSAGES/django.po"
  "app/src/main/res/values/strings.xml":
    destination_path: "app/src/main/res/values-%algebras_locale_code%/strings.xml"
```

#### Placeholder

- `%algebras_locale_code%`: Replaced with the actual locale code (e.g., `en`, `fr`, `es`, `pt_BR`)

#### Locale Code Mapping

You can map language codes to custom destination path values. This is useful when you need to use different locale codes for file paths than what you use for API translation calls.

**Example:**
```yaml
languages:
  - en
  - es
  - {uz_Cyrl: "b+uz+Cyrl"}
  - {pt_BR: "pt-rBR"}
source_files:
  "strings/values/generic_strings.xml":
    destination_path: "strings/values-%algebras_locale_code%/generic_strings.xml"
```

In this example:
- When translating to `uz_Cyrl`, the API uses `uz_Cyrl` for translation, but files are saved to `strings/values-b+uz+Cyrl/generic_strings.xml`
- When translating to `pt_BR`, the API uses `pt_BR` for translation, but files are saved to `strings/values-pt-rBR/generic_strings.xml`
- Languages without mappings (like `en` and `es`) use their own code as the destination value

**Supported YAML formats:**

1. **Dictionary format (recommended):**
   ```yaml
   languages:
     - en
     - {es: "es%sda"}
     - {uz_Cyrl: "b+uz+Cyrl"}
   ```

2. **Inline format:**
   ```yaml
   languages:
     - en
     - es: "es%sda"
     - uz_Cyrl: "b+uz+Cyrl"
   ```

**Important notes:**
- Original language codes (e.g., `uz_Cyrl`) are used for API translation calls
- Mapped codes (e.g., `b+uz+Cyrl`) are used for destination file paths (both reading and writing)
- Unmapped languages default to using their own code as the destination value

#### Examples by Project Type

**Next.js/React (next-i18next)**
```yaml
source_files:
  "public/locales/en/common.json":
    destination_path: "public/locales/%algebras_locale_code%/common.json"
```

**Django (gettext)**
```yaml
source_files:
  "locale/en/LC_MESSAGES/django.po":
    destination_path: "locale/%algebras_locale_code%/LC_MESSAGES/django.po"
```

**Android (values directories)**
```yaml
source_files:
  "app/src/main/res/values/strings.xml":
    destination_path: "app/src/main/res/values-%algebras_locale_code%/strings.xml"
```

**iOS (strings files)**
```yaml
source_files:
  "ios/App/en.lproj/Localizable.strings":
    destination_path: "ios/App/%algebras_locale_code%.lproj/Localizable.strings"
```

**HTML files**
```yaml
source_files:
  "html_files/index.html":
    destination_path: "html_files/index.%algebras_locale_code%.html"
```

**XLIFF files (Angular)**
```yaml
source_files:
  "locale/messages.xlf":
    destination_path: "locale/messages.%algebras_locale_code%.xlf"
xlf:
  default_target_state: "needs-review-translation"
```

### Migration from path_rules

If you're upgrading from the previous `path_rules` system, the CLI will automatically detect your existing configuration and provide backward compatibility. However, we recommend migrating to the new `source_files` format for better control and clarity.

**Old format (deprecated):**
```yaml
path_rules:
  - "public/locales/**/*.json"
  - "!**/node_modules/**"
```

**New format:**
```yaml
source_files:
  "public/locales/en/common.json":
    destination_path: "public/locales/%algebras_locale_code%/common.json"
  "public/locales/en/translation.json":
    destination_path: "public/locales/%algebras_locale_code%/translation.json"
```

To migrate:
1. Run `algebras init --force`. It shows `source_files` mappings for the files it detects (and adds them if your current config finds none)
2. Add the mappings you need to `.algebras.config` and adjust them
3. Remove any `path_rules` entries from your configuration

### Environment Variables

The following environment variables can be used to configure the Algebras CLI:

- `ALGEBRAS_API_KEY`: (Required) API key for Algebras AI translation service
- `ALGEBRAS_BASE_URL`: (Optional) Custom base URL for Algebras AI API (defaults to `https://platform.algebras.ai`)
- `ALGEBRAS_BATCH_SIZE`: (Optional) Number of translations to process in each batch (defaults to 20)
- `ALGEBRAS_MAX_PARALLEL_BATCHES`: (Optional) Maximum number of parallel batches to run (defaults to 5)

## Troubleshooting

### Common Issues

**"error: externally-managed-environment" when installing**
- Your system Python is managed by the OS ([PEP 668](https://peps.python.org/pep-0668/)), so pip won't install into it
- Install with pipx or a virtual environment instead; see [Installation](#installation-methods)
- Don't use `--break-system-packages`: it can break OS tools that depend on the system Python

**"No Algebras configuration found"**
- Run `algebras init` to create the configuration file
- Ensure you're in the correct project directory

**"ALGEBRAS_API_KEY environment variable is not set"**
- Set your API key: `export ALGEBRAS_API_KEY=your_api_key`
- Get your API key from the [Algebras dashboard](https://platform.algebras.ai)

**"Language 'xx' is not configured"**
- Add the language: `algebras add xx`
- Check available languages: `algebras status`

**"No source files found"**
- A source file holds your app's original texts and must exist before you translate; `algebras init` does not create it
- If you have none yet, create one, for example `src/locales/en/common.json` (see [Quick Start](#quick-start)), and run `algebras translate` again
- If your files are somewhere else, map them under `source_files` in `.algebras.config` (see [Source Files Configuration](#source-files-configuration))
- If the message lists missing files, create them or correct their paths. Paths are relative to the folder you run `algebras` in
- `algebras init --force` adds detected source files if the config finds none, and keeps the rest
- `translate` and `update` exit with code `1` in this case

**"the translation would overwrite the source file"**
- The file's `destination_path` has no language placeholder, so the translation would replace your original texts
- Put `%algebras_locale_code%` where the language code belongs, for example `"src/locales/en.json"` with `destination_path: "src/locales/%algebras_locale_code%.json"`

**"already exists and would be replaced, but ... is not listed in the config"**
- `translate` found the source file by itself, and a translation that may be your own work already exists
- To let `translate` keep that translation up to date, list the source file under `source_files` as the message shows (`algebras init --force` adds or shows the mapping)
- Use `--only-missing` to add only missing keys, or `--force` to replace the translation once

**"was written by an older version and iOS ignores it"**
- iOS reads translations from one folder per language (`fr.lproj/Localizable.strings`), not from `en.lproj/Localizable.fr.strings`
- Move the file to the path in the message, or delete it

**Translation quality issues**
- Use `--ui-safe` flag for UI-constrained translations
- Upload a glossary for consistent terminology
- Use custom prompts for specific requirements

**Performance issues**
- Adjust batch size: `--batch-size 10`
- Control parallel batches: `--max-parallel-batches 3`
- Use `--only-missing` to skip unnecessary translations
- Translation cache is automatically used to avoid duplicate API calls
- Check cache location: `~/.algebras.cache` (cache persists between runs)

**Rate limit errors (429)**
- The CLI automatically handles rate limit errors with retry logic and exponential backoff
- Built-in rate limiting (30 requests per minute) prevents most rate limit issues
- If you see rate limit warnings, the CLI will automatically retry with increasing wait times
- No manual intervention needed - the CLI coordinates retries across parallel batches

**Empty string handling**
- Empty or whitespace-only strings are automatically filtered out before API calls
- Empty strings are properly counted as translated if the source is also empty
- This improves accuracy and avoids unnecessary API calls

### Getting Help

- Check the [GitHub Issues](https://github.com/algebras-ai/algebras-cli/issues) for known problems
- Review the [examples](examples/) directory for usage patterns
- Ensure you're using the latest version: `pip install --upgrade algebras-cli`

## Examples

We provide comprehensive examples for different frameworks and file formats:

### Framework Examples

[![Next.js](https://img.shields.io/badge/Next.js-000000?style=flat&logo=next.js&logoColor=white)](https://nextjs.org/) [![React](https://img.shields.io/badge/React-20232A?style=flat&logo=react&logoColor=61DAFB)](https://reactjs.org/) [![Flutter](https://img.shields.io/badge/Flutter-02569B?style=flat&logo=flutter&logoColor=white)](https://flutter.dev/) [![Angular](https://img.shields.io/badge/Angular-DD0031?style=flat&logo=angular&logoColor=white)](https://angular.io/) [![Java](https://img.shields.io/badge/Java-ED8B00?style=flat&logo=java&logoColor=white)](https://www.java.com/) [![Django](https://img.shields.io/badge/Django-092E20?style=flat&logo=django&logoColor=white)](https://djangoproject.com/)

- **[Next.js/React](examples/nextjs-app/)** - JSON-based localization with i18next
- **[Flutter](examples/flutter-app/)** - ARB files for Flutter internationalization
- **[Angular](examples/angular-app/)** - XLIFF files for Angular i18n
- **[XLIFF](examples/xliff-app/)** - Minimal XLIFF example with `.xlf`
- **[Java](examples/java-app/)** - Properties files for Java ResourceBundle
- **[Django](examples/django-app/)** - Gettext PO files for Django

### Format Examples

[![CSV](https://img.shields.io/badge/CSV-239120?style=flat&logo=csv&logoColor=white)](https://en.wikipedia.org/wiki/Comma-separated_values) [![Excel](https://img.shields.io/badge/Excel-217346?style=flat&logo=microsoft-excel&logoColor=white)](https://www.microsoft.com/en-us/microsoft-365/excel) [![HTML](https://img.shields.io/badge/HTML-E34F26?style=flat&logo=html5&logoColor=white)](https://developer.mozilla.org/en-US/docs/Web/HTML) [![Android](https://img.shields.io/badge/Android-3DDC84?style=flat&logo=android&logoColor=white)](https://developer.android.com/)

- **[CSV Translations](examples/csv-translations/)** - Multi-language CSV files
- **[XLSX Translations](examples/xlsx-translations/)** - Multi-language Excel files
- **[HTML](examples/html/)** - HTML files with translatable content
- **[Android](examples/android-app/)** - Android XML string resources

Each example includes:
- Sample source files
- Configuration examples
- Framework-specific setup instructions
- Best practices and tips

## Contributing

Contributions are welcome! Please see our [Contributing Guide](CONTRIBUTE.md) for detailed information on how to get started.

### Quick Start

1. **Fork and clone** the repository
2. **Install in development mode:**
   ```bash
   pip install -e .
   pip install -r requirements-dev.txt
   ```
3. **Run tests:**
   ```bash
   pytest
   ```
4. **Make your changes** and submit a pull request

For complete development setup, testing guidelines, and contribution process, see [CONTRIBUTE.md](CONTRIBUTE.md).

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.
