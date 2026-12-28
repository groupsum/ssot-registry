from __future__ import annotations

import unittest

from ssot_registry.util.formatting import render_payload


class TableFormattingTests(unittest.TestCase):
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
