from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from docling_plus.qa import build_qa_report
from docling_plus.renderer import DoclingMarkdownRenderer

from fixture_docling import nested_document


class QaTests(unittest.TestCase):
    def build(self, expectations: dict) -> dict:
        document = nested_document()
        renderer = DoclingMarkdownRenderer(document, long_cell_threshold=40)
        optimized = renderer.render()
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.docx"
            source.write_bytes(b"fixture")
            return build_qa_report(
                source=source,
                source_sha256="a" * 64,
                conversion_status="success",
                document=document,
                renderer=renderer,
                native_markdown="岗位设置与岗位职责 岗位设置与岗位职责",
                optimized_markdown=optimized,
                expectations=expectations,
            )

    def test_qa_passes_with_matching_expectations(self) -> None:
        report = self.build({"table_count": 2, "nested_table_count": 1, "paths": ["1.1"]})
        self.assertEqual(report["status"], "pass")
        self.assertTrue(all(gate["status"] == "pass" for gate in report["gates"]))
        self.assertEqual(report["metrics"]["nested_table_count"], 1)

    def test_qa_fails_closed_on_wrong_table_expectation(self) -> None:
        report = self.build({"table_count": 99})
        self.assertEqual(report["status"], "fail")
        q08 = next(gate for gate in report["gates"] if gate["gate"] == "Q08")
        self.assertEqual(q08["status"], "fail")
        self.assertIn("table_count expected 99", q08["detail"]["issues"][0])


if __name__ == "__main__":
    unittest.main()
