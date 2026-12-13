# 📦 webpack-dump - Webpack Source Map Inspector

A lightweight Python CLI for recovering embedded JavaScript and TypeScript sources from Webpack Source Maps and reconstructing their original directory structure.

Designed for debugging, reverse engineering of authorized software, build inspection, and digital forensics. Includes automatic terminal colors, source manifests, SHA-256 checksums, and a read-only preview mode.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Webpack](https://img.shields.io/badge/Webpack-Source%20Maps-8DD6F9?logo=webpack&logoColor=black)
![Dependencies](https://img.shields.io/badge/Dependencies-None-brightgreen)

---

## 📑 Table of Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Usage](#usage)
- [Output Overview](#output-overview)
- [Configuration](#configuration)
- [Internals & How It Works](#internals--how-it-works)
- [Known Limitations](#known-limitations)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [Disclaimer](#disclaimer)
- [Links](#links)

---

## Features

- [x] **Source Map v3 Parsing** - Reads embedded source paths and original source text.
- [x] **Directory Reconstruction** - Preserves the logical Webpack source hierarchy on disk.
- [x] **Original File Extensions** - Retains `.ts`, `.tsx`, `.js`, and other supported source names.
- [x] **Single & Multiple Inputs** - Accepts a single JavaScript URL or a newline-separated input file.
- [x] **Source Tree Preview** - Displays cached sources without performing network requests or writing files.
- [x] **Color-Coded Output** - Automatically highlights directories, files, status messages, and errors in interactive terminals.
- [x] **SHA-256 Checksums** - Records hashes for archived maps and embedded source files.
- [x] **Duplicate Handling** - Reuses identical files and keeps conflicting versions in `_variants/`.
- [x] **JSON Reports** - Produces a source manifest and analysis summary.
- [x] **Custom Output Directory** - Overrides the hostname-based default destination.
- [x] **Path Validation** - Rejects unsupported source paths and checks for symlinks in the export tree.
- [x] **Zero Dependencies** - Uses only the Python standard library.

---

## Requirements

- Python 3.10 or newer
- Source Map v3 files containing `sourcesContent`

No third-party packages are required. No `pip install` step!

---

## Installation

Clone the repository and enter the project directory:

```bash
git clone https://github.com/bl4d3rvnner7/webpack-dump.git
cd webpack-dump

# Verify your Python version
python3 --version

# Display available options
python3 webdump.py --help
```

Optional on Linux/macOS:

```bash
chmod +x webdump.py
./webdump.py --help
```

---

## Usage

### Basic Commands

The examples below use `example.com` as a placeholder for a JavaScript asset you are authorized to inspect.

| Command | Description |
| --- | --- |
| `python3 webdump.py --help` | Display CLI options |
| `python3 webdump.py --url https://example.com/main.js` | Preview cached source maps |
| `python3 webdump.py --url https://example.com/main.js --download` | Archive the example Source Map and export its embedded sources |
| `python3 webdump.py --url https://example.com/main.js --output ./review` | Preview maps in a custom output directory |

### Preview Mode

Without `--download`, webdump reads the maps already present in the selected output directory and prints a virtual source tree. No network requests or file writes are made.

### Input File

`--file` accepts a UTF-8 text file containing one JavaScript URL per line. Empty lines, duplicate entries and lines beginning with `#` are ignored. Use either `--url` or `--file`, not both.

---

## Output Overview

### Directory Structure

Example output for the placeholder hostname `example.com`:

```text
dumps/
└── example.com/
    ├── maps/
    │   └── main.js.<hash>.map
    ├── webpack/
    │   └── demo/
    │       └── src/
    │           ├── index.ts
    │           ├── config/
    │           │   └── app.ts
    │           └── helpers/
    │               └── format.js
    └── analysis/
        ├── manifest.json
        ├── source_tree.txt
        └── summary.json
```

| Path | Description |
| --- | --- |
| `maps/` | Archived Source Maps with hash-based filenames |
| `webpack/` | Recovered embedded sources with their original file names |
| `webpack/_variants/` | Conflicting source versions, when present |
| `analysis/manifest.json` | Source paths, hashes, sizes and export status |
| `analysis/source_tree.txt` | Plain-text logical source tree |
| `analysis/summary.json` | Source counts, export counts and warnings |

### JSON Output Format

Illustrative `summary.json` for one map containing three embedded source files:

```json
{
  "maps": 1,
  "entries": 3,
  "unique_paths": 3,
  "embedded": 3,
  "exported_files": 3,
  "warnings": []
}
```

`embedded` counts entries with source content. `exported_files` counts distinct output paths successfully saved or already present with identical content. The counts may differ when paths are unsupported or sources are duplicated.

---

## Configuration

No configuration file is required. All options are controlled through the CLI:

| Flag | Default | Description |
| --- | --- | --- |
| `--url URL` | — | Single JavaScript input URL |
| `--file FILE` | — | Text file containing input URLs |
| `--download` | `False` | Enable map archival and physical source export |
| `--output DIR` | `dumps/<hostname>/` | Custom destination directory |
| `--help` | — | Display help and exit |

Exactly one input option is required. A custom output directory accepts inputs from a single hostname only.

ANSI colors are enabled automatically for interactive terminals. Set the `NO_COLOR` environment variable to disable them. Saved JSON and text reports do not contain ANSI color sequences.

---

## Internals & How It Works

Webdump handles Source Maps as data, without executing the recovered JavaScript or TypeScript.

1. **Input Parsing** - Validates the input and groups entries by hostname.
2. **Map Archival** - Stores valid maps with a SHA-256-derived filename when download mode is enabled.
3. **Map Parsing** - Reads `sources` and `sourcesContent` from Source Map v3 JSON.
4. **Path Validation** - Checks logical source paths before creating the export tree.
5. **Source Export** - Writes embedded text to disk and preserves conflicting versions separately.
6. **Reporting** - Generates the source tree, manifest, and summary.

The preview mode stops at inspection and display. It does not modify the source archive or export tree.

---

## Known Limitations

- Only conventional `.js.map`, `.mjs.map` and `.cjs.map` locations are supported; custom `sourceMappingURL` references are not resolved.
- Indexed Source Maps (`sections`) and inline maps are not supported.
- Missing `sourcesContent` cannot be reconstructed; external source references are not fetched.
- Individual map responses are limited to 32 MiB. HTTP redirects are not followed.
- Unsupported logical paths are skipped. The export path uses `sources`, not `sourceRoot`.
- The source tree represents the available map entries, not necessarily an entire buildable project.
- Download mode reports the maps selected in that invocation. Preview mode displays all cached maps under the selected output directory.

---

## Troubleshooting

| Issue | Explanation / Solution |
| --- | --- |
| `No .map files` | Preview mode requires cached Source Maps in the selected output directory. |
| `not a Source Map v3 object` | The input is not a supported Source Map JSON document. |
| `missing content` | The map contains a source reference without embedded source text. |
| `unsupported path` | The logical source path does not satisfy the exporter's path validation. |
| `indexed source maps are not supported` | This map uses `sections`, which the current parser does not process. |
| Missing terminal colors | Check terminal support and the `NO_COLOR` environment variable. |
| Existing source differs | Inspect the preserved version in `webpack/_variants/`. |

---

## Contributing

Issues and pull requests are welcome!

Potential improvements include indexed-map support, improved source-path normalization, more tests with synthetic maps, and clearer reporting of malformed input.

Please include reproducible test cases using synthetic maps or authorized builds and update the documentation when behavior changes.

---

## Disclaimer

This project is intended for legitimate debugging, source analysis, authorized reverse engineering, and digital forensics. Public accessibility does not by itself grant permission to reuse or redistribute source code. Respect applicable licenses and permissions, and treat recovered code as untrusted data. Do not execute unknown sources or publish dumps containing private information.

---

## Links

- [GitHub Profile - bl4d3rvnner7](https://github.com/bl4d3rvnner7/)
- [Webpack Documentation](https://webpack.js.org/)
- [Source Map Specification](https://tc39.es/ecma426/)
