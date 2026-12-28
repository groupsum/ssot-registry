from __future__ import annotations

import unittest

import yaml
from ssot_registry.util.formatting import render_payload


class YamlFormattingTests(unittest.TestCase):
    def test_top_level_empty_collections(self) -> None:
        for payload in ([], {}):
            with self.subTest(payload=payload):
                self.assertEqual(yaml.safe_load(render_payload(payload, "yaml")), payload)

    def test_nested_empty_collections(self) -> None:
        payload = {
            "features": [],
            "metadata": {},
            "nested": {"values": [[], {}, {"children": []}, "text"]},
            "other": "value",
        }
        self.assertEqual(yaml.safe_load(render_payload(payload, "yaml")), payload)
