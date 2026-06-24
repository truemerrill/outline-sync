import requests


class OutlineError(Exception):
    pass


class OutlineClient:
    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        })

    def _post(self, endpoint: str, payload: dict) -> dict:
        url = f"{self.base_url}/api/{endpoint}"
        response = self.session.post(url, json=payload)
        if not response.ok:
            body = response.text[:200] if response.text else "(empty)"
            raise OutlineError(
                f"{endpoint} failed with status {response.status_code}: {body}"
            )
        try:
            return response.json()
        except requests.exceptions.JSONDecodeError:
            if response.text.lstrip().startswith("<"):
                raise OutlineError(
                    f"{endpoint} received an HTML response instead of JSON — "
                    "the server may require additional authentication."
                )
            raise OutlineError(
                f"{endpoint} returned non-JSON body: {response.text[:200]!r}"
            )

    def get_document(self, document_id: str) -> dict:
        result = self._post("documents.info", {"id": document_id})
        return result["data"]

    def update_document(self, document_id: str, text: str, title: str | None = None) -> dict:
        payload: dict = {"id": document_id, "text": text, "editMode": "replace"}
        if title is not None:
            payload["title"] = title
        result = self._post("documents.update", payload)
        return result["data"]
