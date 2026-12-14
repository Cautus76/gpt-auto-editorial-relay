# GPT Auto Editorial Relay

Automatically prepare a publication package from GPT-assisted editorial text and
one original cover image. Keep the editorial work in ChatGPT or any text editor.
The relay runs locally, validates the content, and produces an immutable JSON
bundle for a CMS or another publishing workflow. It makes no language-model calls.

## Quick start

Requires Python 3.11 or newer. From a checkout:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m editorial compile examples --require-language en --require-language fr
```

The command prints the revision, edition count and output folder. The folder
contains `article.json` and the original `cover.png`, `cover.jpg` or `cover.webp`.
Running the command again with the same article and image produces the same
revision. Existing revisions are never overwritten with different bytes.

## Prepare an article in GPT

Use [these project instructions](prompts/project-instructions.txt) in a ChatGPT
project or paste them into a chat. They tell GPT to write ordinary text or
Markdown with consistent field labels. The package schema is a contract for the
relay and your CMS. The editor does not need to assemble JSON or calculate hashes.

Use one combined text file, or separate files named by language. Every edition
starts with a heading such as `## en` or `## fr`. The source-language file holds
the shared header when using separate files. The [example](examples/) shows both
language metadata and a shared cover. One article has a stable source ID, one
primary topic, optional secondary topics and one cover. Each edition has its own
title, summary, full text, five hashtags, five keywords and image descriptions.

Use `--require-language` for every language required by your workflow. Without
those flags the relay accepts a single source edition or any supplied set of
editions that includes the source language. Language codes are lower-case, like
`en`, `fr`, `pt-br` and `zh-hant`.

## Read from Google Drive

Install [rclone](https://rclone.org/) and configure a Google Drive remote locally.
The relay also works with other rclone remotes that support listing and reading.
The relay only reads source files. Keep the remote configuration and credentials
outside this repository.

```text
Editorial/
└── 2026-01-15/
    └── HARBOR-WEATHER-LOG/
        ├── en.md
        ├── fr.md
        └── cover.png
```

```sh
python -m editorial drive mydrive:Editorial --date 2026-01-15 \
  --article HARBOR-WEATHER-LOG --require-language en --require-language fr
```

The default date is today in UTC. If the date has multiple article subfolders,
provide the exact subfolder with `--article`. A single article can also be stored
directly in the dated folder.

## Validate a package before import

```sh
python -m editorial validate path/to/article.json path/to/cover.png \
  --require-language en --require-language fr
```

Validation checks the [JSON schema](schemas/article-package.schema.json), the
source edition, required languages, cover hash and format, source URLs and
basic HTML structure. Markdown renders with raw HTML disabled. Translations
are checked for matching links and table structure. Editorial review is still
needed for meaning, factual accuracy, rights and image suitability.

The output is ready to hand to an importer you control. The relay does not
include a hosted service, an MCP server, a CMS adapter, or automatic public
posting. Your publishing integration can use `source_id` as a stable record
identifier and the revision for idempotent imports.

## Project layout

- `editorial/` contains the CLI, file intake, compiler and validation.
- `schemas/` defines the package contract.
- `prompts/` contains the editor-facing GPT instructions.
- `examples/` contains a fictional interview and its cover.
- `tests/` verifies compilation and validation.

Run the suite with `python -m unittest discover -s tests -v`.

MIT-licensed. This is an independent project.
