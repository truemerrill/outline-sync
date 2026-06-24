import tomllib
from pathlib import Path

from .models import Config, PageConfig


def _find_config_files(start: Path) -> list[Path]:
    """Walk up from start collecting .outline-sync.toml files. Returns list from root to child."""
    found = []
    current = start.resolve()
    while True:
        candidate = current / ".outline-sync.toml"
        if candidate.exists():
            found.append(candidate)
        parent = current.parent
        if parent == current:
            break
        current = parent
    found.reverse()  # root-first so child values overwrite when merging
    return found


def _load_toml(path: Path) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


def _merge_configs(raw_configs: list[dict]) -> Config:
    """Merge raw dicts from root to child; child scalars win, child pages win on duplicate id."""
    merged: dict = {}
    pages_by_id: dict[str, PageConfig] = {}

    for raw in raw_configs:
        for key in ("base_url", "api_key"):
            if key in raw:
                merged[key] = raw[key]
        for page in raw.get("pages", []):
            pages_by_id[page["id"]] = PageConfig(id=page["id"], filename=page["filename"])

    return Config(
        base_url=merged.get("base_url", ""),
        api_key=merged.get("api_key", ""),
        pages=list(pages_by_id.values()),
    )


def load_config(cwd: Path | None = None, explicit_path: Path | None = None) -> Config:
    if explicit_path is not None:
        raw_configs = [_load_toml(explicit_path)]
    else:
        paths = _find_config_files(cwd or Path.cwd())
        raw_configs = [_load_toml(p) for p in paths]
    return _merge_configs(raw_configs)


def apply_overrides(config: Config, api_key: str | None, base_url: str | None) -> Config:
    return Config(
        base_url=base_url if base_url is not None else config.base_url,
        api_key=api_key if api_key is not None else config.api_key,
        pages=config.pages,
    )
