import json

import pytest
import responses

from outline_sync.client import OutlineClient, OutlineError

BASE_URL = "https://outline.example.com"
DOC_RESPONSE = {
    "data": {
        "id": "uuid-1",
        "title": "Test Doc",
        "text": "# Hello World",
        "url": "/doc/test-doc-abc123",
        "urlId": "abc123",
        "updatedAt": "2026-06-24T12:00:00.000Z",
    }
}


@pytest.fixture
def client():
    return OutlineClient(BASE_URL, "test-key")


@responses.activate
def test_get_document_returns_data(client):
    responses.add(responses.POST, f"{BASE_URL}/api/documents.info", json=DOC_RESPONSE)

    doc = client.get_document("uuid-1")

    assert doc["id"] == "uuid-1"
    assert doc["title"] == "Test Doc"
    assert doc["text"] == "# Hello World"


@responses.activate
def test_get_document_sends_correct_payload(client):
    responses.add(responses.POST, f"{BASE_URL}/api/documents.info", json=DOC_RESPONSE)

    client.get_document("uuid-1")

    payload = json.loads(responses.calls[0].request.body)
    assert payload == {"id": "uuid-1"}


@responses.activate
def test_update_document_sends_correct_payload(client):
    responses.add(responses.POST, f"{BASE_URL}/api/documents.update", json=DOC_RESPONSE)

    client.update_document("uuid-1", "# Updated text")

    payload = json.loads(responses.calls[0].request.body)
    assert payload["id"] == "uuid-1"
    assert payload["text"] == "# Updated text"
    assert payload["editMode"] == "replace"


@responses.activate
def test_update_document_with_title(client):
    responses.add(responses.POST, f"{BASE_URL}/api/documents.update", json=DOC_RESPONSE)

    client.update_document("uuid-1", "# Content", title="New Title")

    payload = json.loads(responses.calls[0].request.body)
    assert payload["title"] == "New Title"


@responses.activate
def test_non_2xx_raises_outline_error(client):
    responses.add(
        responses.POST,
        f"{BASE_URL}/api/documents.info",
        json={"error": "Not found"},
        status=404,
    )

    with pytest.raises(OutlineError) as exc_info:
        client.get_document("missing-id")

    assert "404" in str(exc_info.value)
    assert "documents.info" in str(exc_info.value)


@responses.activate
def test_auth_header_is_set(client):
    responses.add(responses.POST, f"{BASE_URL}/api/documents.info", json=DOC_RESPONSE)

    client.get_document("uuid-1")

    headers = responses.calls[0].request.headers
    assert headers["Authorization"] == "Bearer test-key"
