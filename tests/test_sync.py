import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from outline_sync.sync import META_FILE, ConflictError, SyncError, pull_document, push_document

DOC = {
    "id": "uuid-1",
    "title": "Test Doc",
    "text": "# Hello World",
    "url": "/doc/test-doc-abc123",
    "urlId": "abc123",
    "updatedAt": "2026-06-24T12:00:00.000Z",
}

UPDATED_DOC = {**DOC, "updatedAt": "2026-06-24T13:00:00.000Z"}


@pytest.fixture
def cwd(tmp_path):
    return tmp_path


@pytest.fixture
def mock_client():
    client = MagicMock()
    client.get_document.return_value = DOC
    client.update_document.return_value = UPDATED_DOC
    return client


def test_pull_writes_markdown_file(cwd, mock_client):
    output = cwd / "test.md"
    pull_document("uuid-1", output, mock_client, cwd)
    assert output.read_text(encoding="utf-8") == "# Hello World"


def test_pull_writes_metadata(cwd, mock_client):
    output = cwd / "test.md"
    pull_document("uuid-1", output, mock_client, cwd)

    meta = json.loads((cwd / META_FILE).read_text(encoding="utf-8"))
    assert "uuid-1" in meta
    assert meta["uuid-1"]["filename"] == "test.md"
    assert meta["uuid-1"]["outline_updated_at"] == "2026-06-24T12:00:00.000Z"
    assert meta["uuid-1"]["title"] == "Test Doc"
    assert meta["uuid-1"]["outline_url"] == "/doc/test-doc-abc123"


def test_pull_derives_filename_from_url_id_when_no_output_path(cwd, mock_client):
    path = pull_document("uuid-1", None, mock_client, cwd)
    assert path == cwd / "abc123.md"
    assert path.exists()


def test_pull_multiple_docs_coexist_in_meta(cwd, mock_client):
    pull_document("uuid-1", cwd / "first.md", mock_client, cwd)

    mock_client.get_document.return_value = {
        **DOC,
        "id": "uuid-2",
        "title": "Second Doc",
        "urlId": "def456",
        "updatedAt": "2026-06-24T10:00:00.000Z",
    }
    pull_document("uuid-2", cwd / "second.md", mock_client, cwd)

    meta = json.loads((cwd / META_FILE).read_text(encoding="utf-8"))
    assert "uuid-1" in meta
    assert "uuid-2" in meta
    assert meta["uuid-1"]["filename"] == "first.md"
    assert meta["uuid-2"]["filename"] == "second.md"


def test_pull_raises_on_missing_text_field(cwd, mock_client):
    mock_client.get_document.return_value = {**DOC, "text": None}
    with pytest.raises(SyncError, match="'text' field missing"):
        pull_document("uuid-1", cwd / "test.md", mock_client, cwd)


def test_push_sends_correct_text(cwd, mock_client):
    input_file = cwd / "test.md"
    input_file.write_text("# My Content", encoding="utf-8")
    push_document("uuid-1", input_file, mock_client, cwd)
    mock_client.update_document.assert_called_once_with("uuid-1", "# My Content")


def test_push_updates_meta_with_new_updated_at(cwd, mock_client):
    meta_seed = {
        "uuid-1": {
            "filename": "test.md",
            "title": "Test Doc",
            "outline_url": "/doc/test",
            "last_pulled_at": "2026-06-24T11:00:00Z",
            "outline_updated_at": "2026-06-24T12:00:00.000Z",
        }
    }
    (cwd / META_FILE).write_text(json.dumps(meta_seed), encoding="utf-8")

    input_file = cwd / "test.md"
    input_file.write_text("# Edited", encoding="utf-8")
    push_document("uuid-1", input_file, mock_client, cwd)

    meta = json.loads((cwd / META_FILE).read_text(encoding="utf-8"))
    assert meta["uuid-1"]["outline_updated_at"] == "2026-06-24T13:00:00.000Z"


def test_push_raises_conflict_when_remote_changed(cwd, mock_client):
    meta_seed = {
        "uuid-1": {
            "filename": "test.md",
            "title": "Test Doc",
            "outline_url": "/doc/test",
            "last_pulled_at": "2026-06-24T11:00:00Z",
            "outline_updated_at": "2026-06-24T10:00:00.000Z",  # stale
        }
    }
    (cwd / META_FILE).write_text(json.dumps(meta_seed), encoding="utf-8")

    input_file = cwd / "test.md"
    input_file.write_text("# My edits", encoding="utf-8")

    # Remote returns updatedAt = 2026-06-24T12:00:00.000Z (newer than stored)
    with pytest.raises(ConflictError, match="was updated at"):
        push_document("uuid-1", input_file, mock_client, cwd)

    mock_client.update_document.assert_not_called()


def test_push_proceeds_when_timestamps_match(cwd, mock_client):
    meta_seed = {
        "uuid-1": {
            "filename": "test.md",
            "title": "Test Doc",
            "outline_url": "/doc/test",
            "last_pulled_at": "2026-06-24T11:00:00Z",
            "outline_updated_at": "2026-06-24T12:00:00.000Z",  # matches remote
        }
    }
    (cwd / META_FILE).write_text(json.dumps(meta_seed), encoding="utf-8")

    input_file = cwd / "test.md"
    input_file.write_text("# My edits", encoding="utf-8")
    push_document("uuid-1", input_file, mock_client, cwd)

    mock_client.update_document.assert_called_once()


def test_push_raises_sync_error_when_file_missing(cwd, mock_client):
    with pytest.raises(SyncError, match="file not found"):
        push_document("uuid-1", cwd / "nonexistent.md", mock_client, cwd)
