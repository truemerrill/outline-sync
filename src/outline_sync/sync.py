import json
from datetime import datetime, timezone
from pathlib import Path

from .client import OutlineClient
from .config import Config
from .models import PageMetadata

META_FILE = ".outline-sync.meta.json"


class ConflictError(Exception):
    pass


class SyncError(Exception):
    pass


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_meta(cwd: Path) -> dict:
    path = cwd / META_FILE
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def _save_meta(cwd: Path, meta: dict) -> None:
    (cwd / META_FILE).write_text(json.dumps(meta, indent=2), encoding="utf-8")


def pull_document(
    document_id: str,
    output_path: Path | None,
    client: OutlineClient,
    cwd: Path,
) -> Path:
    doc = client.get_document(document_id)

    text = doc.get("text")
    if text is None:
        raise SyncError(f"'text' field missing in API response for document {document_id}")

    if output_path is None:
        url_id = doc.get("urlId", document_id)
        output_path = cwd / f"{url_id}.md"

    output_path.write_text(text, encoding="utf-8")

    meta = _load_meta(cwd)
    meta[document_id] = PageMetadata(
        filename=str(output_path.relative_to(cwd)),
        title=doc.get("title", ""),
        outline_url=doc.get("url", ""),
        last_pulled_at=_utc_now(),
        outline_updated_at=doc.get("updatedAt", ""),
    ).to_dict()
    _save_meta(cwd, meta)

    return output_path


def push_document(
    document_id: str,
    input_path: Path,
    client: OutlineClient,
    cwd: Path,
) -> None:
    if not input_path.exists():
        raise SyncError(f"file not found: {input_path}")

    meta = _load_meta(cwd)
    stored = PageMetadata.from_dict(meta.get(document_id, {}))

    current_doc = client.get_document(document_id)
    remote_updated_at = current_doc.get("updatedAt", "")

    if stored.outline_updated_at and remote_updated_at != stored.outline_updated_at:
        raise ConflictError(
            f"Remote document {document_id} was updated at {remote_updated_at} "
            f"but local metadata shows {stored.outline_updated_at}. "
            "Pull the latest version before pushing."
        )

    text = input_path.read_text(encoding="utf-8")
    updated_doc = client.update_document(document_id, text)

    meta[document_id] = PageMetadata(
        filename=stored.filename or str(input_path.relative_to(cwd)),
        title=stored.title,
        outline_url=stored.outline_url,
        last_pulled_at=stored.last_pulled_at,
        outline_updated_at=updated_doc.get("updatedAt", ""),
    ).to_dict()
    _save_meta(cwd, meta)


def pull_all(config: Config, client: OutlineClient, cwd: Path) -> None:
    if not config.pages:
        raise SyncError(
            "No pages defined in config. Add [[pages]] entries or provide a document ID."
        )
    for page in config.pages:
        path = pull_document(page.id, cwd / page.filename, client, cwd)
        print(f"Pulled: {path}")


def push_all(config: Config, client: OutlineClient, cwd: Path) -> None:
    if not config.pages:
        raise SyncError(
            "No pages defined in config. Add [[pages]] entries or provide a document ID."
        )
    for page in config.pages:
        push_document(page.id, cwd / page.filename, client, cwd)
        print(f"Pushed: {cwd / page.filename}")
