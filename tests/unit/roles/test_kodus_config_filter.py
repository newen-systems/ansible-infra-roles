"""Unit tests for roles/kodus/filter_plugins/kodus_config.py."""
from __future__ import annotations

import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
MODULE_PATH = REPO_ROOT / "roles" / "kodus" / "filter_plugins" / "kodus_config.py"

spec = importlib.util.spec_from_file_location("kodus_config", MODULE_PATH)
kc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kc)


def test_unwrap_nested_leaves_and_lists():
    resolved = {
        "runOnDraft": {"value": True, "level": "default"},
        "reviewOptions": {"bug": {"value": True, "level": "global"}},
        "ignorePaths": {
            "value": ["**/*.lock"],
            "level": "global",
            "overriddenValue": ["**/*.json"],
            "overriddenLevel": "default",
        },
    }
    assert kc.kodus_unwrap(resolved) == {
        "runOnDraft": True,
        "reviewOptions": {"bug": True},
        "ignorePaths": ["**/*.lock"],
    }


def test_dict_with_extra_keys_is_not_a_leaf():
    node = {"value": 1, "level": "x", "other": 2}
    assert kc.kodus_unwrap(node) == node
