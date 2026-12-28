from __future__ import annotations

import tomllib
import unittest

from ssot_registry.util.formatting import render_payload


class TomlLiteralKeyTests(unittest.TestCase):
    def test_scalar_key_with_dot_is_literal(self) -> None:
        payload = {"a.b": 1, "simple-key_123": 2}
        rendered = render_payload(payload, "toml")
        self.assertEqual(tomllib.loads(rendered), payload)
        self.assertIn("simple-key_123 = 2", rendered)

    def test_quoted_keys_in_tables_and_arrays_of_tables(self) -> None:
        payload = {
            "with space": {"quote\"": "value", "back\\slash": 3},
            "array.items": [{"line\nbreak": 4}, {"": 5}],
            "unicode🔑": True,
            "control\x7f": 6,
        }
        self.assertEqual(tomllib.loads(render_payload(payload, "toml")), payload)
