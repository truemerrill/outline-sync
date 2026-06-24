import sys
from pathlib import Path

import click

from .client import OutlineClient, OutlineError
from .config import apply_overrides, load_config
from .sync import ConflictError, SyncError, pull_all, pull_document, push_all, push_document


def _make_client(config) -> OutlineClient:
    if not config.api_key:
        raise click.ClickException(
            "api_key is not set. Add it to .outline-sync.toml or pass --api-key."
        )
    if not config.base_url:
        raise click.ClickException(
            "base_url is not set. Add it to .outline-sync.toml or pass --base-url."
        )
    return OutlineClient(base_url=config.base_url, api_key=config.api_key)


@click.group()
@click.option("--api-key", default=None, help="Outline API key (overrides config)")
@click.option("--base-url", default=None, help="Outline base URL (overrides config)")
@click.option(
    "--config",
    "config_path",
    default=None,
    type=click.Path(exists=True),
    help="Explicit config file path (disables directory tree walk)",
)
@click.pass_context
def main(ctx, api_key, base_url, config_path):
    ctx.ensure_object(dict)
    explicit = Path(config_path) if config_path else None
    config = load_config(explicit_path=explicit)
    config = apply_overrides(config, api_key=api_key, base_url=base_url)
    ctx.obj["config"] = config


@main.command()
@click.argument("document_id", required=False)
@click.argument("output_file", required=False)
@click.pass_context
def pull(ctx, document_id, output_file):
    """Pull one or all Outline documents to local Markdown files."""
    config = ctx.obj["config"]
    cwd = Path.cwd()

    try:
        client = _make_client(config)
        if document_id:
            output_path = Path(output_file) if output_file else None
            path = pull_document(document_id, output_path, client, cwd)
            print(f"Pulled: {path}")
        else:
            pull_all(config, client, cwd)
    except (SyncError, OutlineError) as e:
        raise click.ClickException(str(e))


@main.command()
@click.argument("document_id", required=False)
@click.argument("input_file", required=False, type=click.Path())
@click.pass_context
def push(ctx, document_id, input_file):
    """Push one or all local Markdown files back to Outline."""
    config = ctx.obj["config"]
    cwd = Path.cwd()

    try:
        client = _make_client(config)
        if document_id:
            if not input_file:
                raise click.UsageError("INPUT_FILE is required when DOCUMENT_ID is provided.")
            push_document(document_id, Path(input_file), client, cwd)
            print(f"Pushed: {input_file}")
        else:
            push_all(config, client, cwd)
    except ConflictError as e:
        raise click.ClickException(f"Conflict: {e}")
    except (SyncError, OutlineError) as e:
        raise click.ClickException(str(e))
