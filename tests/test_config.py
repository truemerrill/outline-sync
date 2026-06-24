from pathlib import Path

import pytest

from outline_sync.config import _find_config_files, _merge_configs, apply_overrides, load_config
from outline_sync.models import Config


def test_child_scalar_overrides_parent():
    configs = [
        {"base_url": "https://parent.example.com", "api_key": "parent-key"},
        {"base_url": "https://child.example.com"},
    ]
    config = _merge_configs(configs)
    assert config.base_url == "https://child.example.com"
    assert config.api_key == "parent-key"


def test_pages_merged_child_wins_on_duplicate_id():
    configs = [
        {"pages": [
            {"id": "uuid-1", "filename": "parent.md"},
            {"id": "uuid-2", "filename": "other.md"},
        ]},
        {"pages": [
            {"id": "uuid-1", "filename": "child.md"},
        ]},
    ]
    config = _merge_configs(configs)
    by_id = {p.id: p for p in config.pages}
    assert by_id["uuid-1"].filename == "child.md"
    assert by_id["uuid-2"].filename == "other.md"


def test_empty_configs_returns_defaults():
    config = _merge_configs([])
    assert config.base_url == ""
    assert config.api_key == ""
    assert config.pages == []


def test_single_config_no_pages():
    config = _merge_configs([{"base_url": "https://example.com", "api_key": "key"}])
    assert config.base_url == "https://example.com"
    assert config.pages == []


def test_apply_overrides_api_key():
    config = Config(base_url="https://example.com", api_key="original-key")
    result = apply_overrides(config, api_key="new-key", base_url=None)
    assert result.api_key == "new-key"
    assert result.base_url == "https://example.com"


def test_apply_overrides_base_url():
    config = Config(base_url="https://original.com", api_key="key")
    result = apply_overrides(config, api_key=None, base_url="https://override.com")
    assert result.base_url == "https://override.com"
    assert result.api_key == "key"


def test_apply_overrides_none_values_leave_config_unchanged():
    config = Config(base_url="https://example.com", api_key="key")
    result = apply_overrides(config, api_key=None, base_url=None)
    assert result.base_url == config.base_url
    assert result.api_key == config.api_key


def test_load_config_tree_walk(tmp_path):
    parent = tmp_path / "parent"
    child = parent / "child"
    child.mkdir(parents=True)

    (parent / ".outline-sync.toml").write_text(
        'api_key = "parent-key"\nbase_url = "https://parent.com"\n',
        encoding="utf-8",
    )
    (child / ".outline-sync.toml").write_text(
        'api_key = "child-key"\n',
        encoding="utf-8",
    )

    config = load_config(cwd=child)
    assert config.api_key == "child-key"
    assert config.base_url == "https://parent.com"


def test_load_config_no_files_returns_defaults(tmp_path):
    config = load_config(cwd=tmp_path)
    assert config.base_url == ""
    assert config.api_key == ""
    assert config.pages == []


def test_load_config_explicit_path(tmp_path):
    config_file = tmp_path / "my-config.toml"
    config_file.write_text(
        'api_key = "explicit-key"\nbase_url = "https://explicit.com"\n',
        encoding="utf-8",
    )
    config = load_config(explicit_path=config_file)
    assert config.api_key == "explicit-key"
    assert config.base_url == "https://explicit.com"


def test_find_config_files_order(tmp_path):
    grandparent = tmp_path / "a"
    parent = grandparent / "b"
    child = parent / "c"
    child.mkdir(parents=True)

    (grandparent / ".outline-sync.toml").write_text("", encoding="utf-8")
    (child / ".outline-sync.toml").write_text("", encoding="utf-8")

    found = _find_config_files(child)
    assert found[0] == grandparent / ".outline-sync.toml"
    assert found[-1] == child / ".outline-sync.toml"
