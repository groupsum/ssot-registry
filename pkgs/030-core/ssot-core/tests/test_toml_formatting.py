from __future__ import annotations

import tomllib
import unittest

from ssot_registry.util.formatting import render_payload


class TomlFormattingTests(unittest.TestCase):
    def test_nested_tables_preserve_their_parent_paths(self) -> None:
        payload = {
            "a": {"b": {"c": 1}},
            "other": {"b": {"c": 2}},
            "title": "example",
        }
        self.assertEqual(tomllib.loads(render_payload(payload, "toml")), payload)

    def test_nested_arrays_of_tables_preserve_parent_paths(self) -> None:
        payload = {
            "a": {"items": [{"name": "first"}, {"name": "second"}]},
            "other": {"items": [{"name": "third"}]},
        }
        self.assertEqual(tomllib.loads(render_payload(payload, "toml")), payload)

    def test_nested_tables_belong_to_the_correct_array_element(self) -> None:
        payload = {
            "items": [
                {"name": "first", "details": {"value": 1}, "children": [{"id": 1}]},
                {"name": "second", "details": {"value": 2}, "children": [{"id": 2}]},
            ],
        }
        self.assertEqual(tomllib.loads(render_payload(payload, "toml")), payload)

    def test_flat_tables_and_empty_nested_tables_round_trip(self) -> None:
        payload = {"name": "example", "a": {"b": {}}, "items": [{"id": 1}]}
        self.assertEqual(tomllib.loads(render_payload(payload, "toml")), payload)
