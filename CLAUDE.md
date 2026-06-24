# CLAUDE.md

## Goal

Build a Python package called `outline-sync` that provides a client library and CLI for syncing Outline documents to local Markdown files, editing them locally, and pushing changes back via the Outline API.

The desired workflow is:

```bash
# Pull all pages listed in .outline-sync.toml
outline-sync pull

# Pull a single page ad-hoc (no config entry required)
outline-sync pull <document_id> [output_file.md]

# Edit locally with Claude, VS Code, Vim, etc.
claude output_file.md

# Review changes
git diff

# Push all tracked pages
outline-sync push

# Push a single page ad-hoc
outline-sync push <document_id> <file.md>
```

## Repository structure

```text
outline-sync/
  pyproject.toml
  README.md
  .outline-sync.toml.example
  .gitignore
  src/
    outline_sync/
      __init__.py
      client.py       # Outline API client
      config.py       # config loading and merging
      models.py       # Document, Metadata dataclasses
      sync.py         # pull/push logic
      cli.py          # Click CLI entry point
  tests/
    test_client.py    # mocked HTTP tests for the API client
    test_config.py    # config merge / walk-up tests
    test_sync.py      # pull/push logic tests with mocked client
```

## Configuration

### Config file: `.outline-sync.toml`

Configuration is read from `.outline-sync.toml` files. When a command runs, walk up the directory tree from the current working directory, collecting every `.outline-sync.toml` found up to the filesystem root. Merge them with **child keys taking precedence over parent keys**.

This lets you place shared settings (e.g. `api_key`, `base_url`) in a root-level config and per-project page lists in nested directories:

```
~/projects/.outline-sync.toml        ← api_key, base_url
~/projects/my-docs/.outline-sync.toml ← pages list
```

**Example `.outline-sync.toml`:**

```toml
base_url = "https://app.getoutline.com"
api_key  = "your_api_key_here"

[[pages]]
id       = "uuid-1"
filename = "project-plan.md"

[[pages]]
id       = "uuid-2"
filename = "roadmap.md"
```

`[[pages]]` entries are merged by appending child entries after parent entries (children win on duplicate `id`). Top-level scalar keys (`base_url`, `api_key`) follow child-wins semantics.

### CLI flags

All config values can be overridden by CLI flags. Precedence (highest to lowest):

1. CLI flags (`--api-key`, `--base-url`)
2. Child `.outline-sync.toml` entries
3. Parent `.outline-sync.toml` entries (walking up the tree)

**Do not read from environment variables.** Config comes from files and CLI flags only.

### Example `.outline-sync.toml.example`

```toml
base_url = "https://app.getoutline.com"
api_key  = ""

# [[pages]]
# id       = "your-document-uuid"
# filename = "local-file.md"
```

Add `.outline-sync.toml` to `.gitignore` if the file contains an API key. Add `.outline-sync.toml.example` to version control.

## Package setup

Use `pyproject.toml` (no `setup.py`). Register the CLI entry point:

```toml
[project.scripts]
outline-sync = "outline_sync.cli:main"
```

Dependencies: `requests`, `click`, `tomllib` (stdlib in Python 3.11+; use `tomli` as a backport for 3.10).

## CLI

Implemented with Click in `src/outline_sync/cli.py`.

### Global options (available on all subcommands)

```
--api-key TEXT      Outline API key (overrides config)
--base-url TEXT     Outline base URL (overrides config)
--config PATH       Explicit config file path (disables tree walk)
```

### `outline-sync pull [DOC_ID] [OUTPUT_FILE]`

- With no arguments: pull all pages listed in the resolved config.
- With `DOC_ID`: pull that single document. `OUTPUT_FILE` defaults to `<urlId>.md` if not given.
- Pages land in the **current working directory** (or the path given in `OUTPUT_FILE`).
- Writes a metadata sidecar file (see Metadata section).

### `outline-sync push [DOC_ID] [INPUT_FILE]`

- With no arguments: push all pages listed in the resolved config.
- With `DOC_ID INPUT_FILE`: push that single file to that document.
- Performs conflict detection before pushing (see Push behavior).

### `outline-sync status`

For each page in the resolved config, show whether the local file is ahead, behind, or in sync with Outline (based on stored metadata timestamps). Nice to have — implement after pull/push are solid.

## API

All requests are `POST` with a JSON body. The base URL comes from config.

Use headers:

```http
Authorization: Bearer <api_key>
Content-Type: application/json
```

### `POST /api/documents.info`

Fetch a document by ID.

**Request body:**

```json
{ "id": "<document_id>" }
```

`id` is a UUID. Alternatively `shareId` (UUID) can be used for public shares.

**Response shape:**

```json
{
  "data": {
    "id": "uuid",
    "title": "Document Title",
    "text": "# Markdown body...",
    "url": "/doc/slug-urlId",
    "urlId": "abc1234567",
    "collectionId": "uuid",
    "createdAt": "2026-01-01T00:00:00.000Z",
    "updatedAt": "2026-06-24T12:00:00.000Z",
    "publishedAt": "2026-01-01T00:00:00.000Z"
  },
  "policies": [...]
}
```

Key fields: `data.text` is the Markdown body; `data.updatedAt` is the last-modified timestamp used for conflict detection.

### `POST /api/documents.update`

Update a document's content.

**Request body:**

```json
{
  "id": "<document_id>",
  "title": "Document Title",
  "text": "# Updated Markdown body...",
  "editMode": "replace"
}
```

Required: `id`. Optional fields:

| Field | Type | Notes |
|---|---|---|
| `title` | string | Document title |
| `text` | string | Markdown body |
| `editMode` | string | `"replace"` (default), `"append"`, `"prepend"`, `"patch"` |
| `publish` | boolean | Publish a draft |
| `done` | boolean | Mark editing as done |

Use `editMode: "replace"` (or omit it) to fully overwrite the document body.

**Response shape:** Same as `documents.info` — returns the updated document under `data`.

## Pull behavior

1. Resolve config (tree walk + CLI flag overrides).
2. Validate `api_key` and `base_url` are present; fail with a clear message if not.
3. For each target document, call `POST /api/documents.info`.
4. Write `data.text` (Markdown) to the output file in the current working directory.
5. Write a metadata sidecar file (see below).

## Push behavior

1. Resolve config (tree walk + CLI flag overrides).
2. For each target document:
   a. Read the local Markdown file.
   b. Load the metadata sidecar if it exists.
   c. Call `POST /api/documents.info` to get the current remote `updatedAt`.
   d. Compare remote `updatedAt` against the `outline_updated_at` stored in metadata.
   e. If the remote changed since the last pull, **abort with a clear conflict warning**. Do not overwrite.
   f. If no conflict, call `POST /api/documents.update` with `text` (and optionally `title`).
   g. Update the metadata sidecar with the new `updatedAt` returned by the update response.

Do not blindly overwrite remote changes.

## Metadata

Write a single `.outline-sync.meta.json` file in the current working directory. It holds metadata for all tracked documents, keyed by document ID.

```json
{
  "uuid-1": {
    "filename": "project-plan.md",
    "title": "Project Plan",
    "outline_url": "/doc/project-plan-abc123",
    "last_pulled_at": "2026-06-24T12:00:00Z",
    "outline_updated_at": "2026-06-24T11:00:00Z"
  },
  "uuid-2": {
    "filename": "roadmap.md",
    "title": "Roadmap",
    "outline_url": "/doc/roadmap-def456",
    "last_pulled_at": "2026-06-24T12:00:00Z",
    "outline_updated_at": "2026-06-23T09:00:00Z"
  }
}
```

Use UTC ISO-8601 timestamps. Key by document ID (not filename) so that renaming the local file does not break conflict detection.

To update: load the full object, set or replace the entry for the relevant document ID, write the file back. Add `.outline-sync.meta.json` to `.gitignore` if users do not want to track it.

## Shared client (`client.py`)

`OutlineClient` class with methods:

- `__init__(self, base_url: str, api_key: str)`
- `get_document(self, document_id: str) -> dict`
- `update_document(self, document_id: str, text: str, title: str | None = None) -> dict`

Use `requests.Session` with the auth header set once on the session.

## Error handling

Fail clearly when:

- `api_key` or `base_url` is not set
- The document ID is missing when required
- The local Markdown file does not exist on push
- Outline returns a non-2xx response (include status code and response body in the message)
- `data.text` is missing in the API response
- A remote edit conflict is detected on push

Print actionable error messages. Use `sys.exit(1)` on fatal errors (or Click's `UsageError`/`ClickException`).

## Markdown handling

Treat the document body as Markdown. Do not transform it. Write files as UTF-8.

## Tests

Use `pytest`. Mock all HTTP with `responses` or `unittest.mock`.

### `test_client.py`

- Test `get_document` returns parsed document dict.
- Test `update_document` sends correct payload and returns response.
- Test non-2xx response raises a clear exception.

### `test_config.py`

- Test that child `.outline-sync.toml` scalars override parent scalars.
- Test that `[[pages]]` lists are merged with child entries winning on duplicate `id`.
- Test that CLI flag values override config file values.
- Test that missing config files are handled gracefully (no error).

### `test_sync.py`

- Test pull writes Markdown file and updates `.outline-sync.meta.json`.
- Test push sends the correct `text` to `update_document`.
- Test push aborts with a conflict error when remote `updatedAt` has changed.
- Test push proceeds when `updatedAt` matches.
- Test that metadata for multiple documents coexists correctly in the single JSON file.

## Git workflow (README should document this)

```bash
# First pull
outline-sync pull
git add .
git commit -m "Pull Outline baseline"

# Edit locally
claude roadmap.md

# Review and push
git diff
outline-sync push
```

Add `.outline-sync.toml` and `.outline-sync.meta.json` to `.gitignore` as appropriate.

## Implementation constraints

- Python 3.11+.
- Use `requests`, `click`, `tomllib` (stdlib).
- No frameworks beyond these.
- No background jobs, daemon behavior, or bulk export logic.
- Keep `client.py`, `config.py`, `sync.py`, and `cli.py` focused and easy to read independently.

## Acceptance criteria

- `pyproject.toml` declares the package and `outline-sync` entry point.
- `outline-sync pull` and `outline-sync push` work with a valid `.outline-sync.toml`.
- `outline-sync pull <doc_id>` and `outline-sync push <doc_id> <file>` work without a config entry.
- Config tree-walk merges correctly (child overrides parent).
- CLI flags override config values.
- Push refuses to overwrite when the remote document changed since last pull.
- All three test modules pass with mocked HTTP.
- README documents the full workflow including config file format and git workflow.
