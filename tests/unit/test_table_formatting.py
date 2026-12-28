from __future__ import annotations

import unittest

from ssot_registry.util.formatting import render_payload


class TableFormattingTests(unittest.TestCase):
    def test_empty_table_has_a_message(self) -> None:
        for payload in ([], {"entities": []}, {"nodes": []}, {"edges": []}):
            for output_format in ("df", "dataframe", "table"):
                with self.subTest(payload=payload, output_format=output_format):
                    self.assertEqual(render_payload(payload, output_format), "No records found.\n")
        self.assertEqual(render_payload([], "json"), "[]")
        self.assertEqual(render_payload([], "csv"), "\r\n")

    def test_multiline_cells_do_not_break_column_alignment(self) -> None:
        for newline in ("\n", "\r\n"):
            with self.subTest(newline=repr(newline)):
                payload = [
                    {"id": "a", "description": f"first{newline}second", "status": "ready"},
                    {"id": "b", "description": "short", "status": "done"},
                ]
                for output_format in ("df", "dataframe", "table"):
                    with self.subTest(output_format=output_format):
                        header, divider, first, second = render_payload(payload, output_format).splitlines()
                        self.assertIn(r"first\nsecond", first)
                        status_start = header.index("status")
                        self.assertEqual(first.index("ready"), status_start)
                        self.assertEqual(second.index("done"), status_start)
                        self.assertEqual(len(header), len(divider))
