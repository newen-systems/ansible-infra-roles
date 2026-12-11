"""Filters for the Kodus code-review settings API."""
from __future__ import annotations

_LEAF_KEYS = {"value", "level", "overriddenValue", "overriddenLevel"}


def kodus_unwrap(node):
    """Strip Kodus's {value, level} leaf wrappers from a resolved config.

    GET /parameters/code-review-parameter returns every setting as
    {"value": ..., "level": "default|global|repository|..."}, plus
    overriddenValue/overriddenLevel when it overrides a default. Unwrapped,
    it has the same shape as the configValue the POST accepts, so the
    two can be compared.
    """
    if isinstance(node, dict):
        if {"value", "level"} <= set(node) <= _LEAF_KEYS:
            return node["value"]
        return {key: kodus_unwrap(child) for key, child in node.items()}
    return node


class FilterModule:
    def filters(self):
        return {"kodus_unwrap": kodus_unwrap}
