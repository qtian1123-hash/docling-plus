from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from docling_plus.converter import convert_document, verify_manifest


SOURCE_VALUE = os.environ.get("DOCLING_PLUS_QIZHONG_SOURCE")
SOURCE = Path(SOURCE_VALUE).expanduser().resolve() if SOURCE_VALUE else None


@unittest.skipUnless(SOURCE is not None and SOURCE.is_file(), "未设置成都七中真实验收件")
class QizhongIntegrationTests(unittest.TestCase):
    def test_real_docx_package(self) -> None:
        assert SOURCE is not None
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "package"
            result = convert_document(
                SOURCE,
                output,
                expectations={"table_count": 20, "nested_table_count": 2, "paths": ["9.1", "9.2"]},
            )
            self.assertEqual(result["status"], "pass")
            index = json.loads((output / "table-index.json").read_text(encoding="utf-8"))
            self.assertEqual(len(index["tables"]), 20)
            self.assertTrue({"9.1", "9.2"} <= {item["table_path"] for item in index["tables"]})
            optimized = (output / "document.optimized.md").read_text(encoding="utf-8")
            self.assertEqual(optimized.count("岗位设置与岗位职责"), 1)
            self.assertIn("#### 1｜项目经理", optimized)
            self.assertIn("#### 14｜蒸饭组", optimized)
            self.assertIn("IS022000", optimized)

            doc = json.loads((output / "document.docling.json").read_text(encoding="utf-8"))
            staffing = doc["tables"][9]["data"]
            rows: dict[int, dict[int, str]] = {}
            for item in staffing["table_cells"]:
                rows.setdefault(item["start_row_offset_idx"], {})[
                    item["start_col_offset_idx"]
                ] = item.get("text", "").strip()
            posts = []
            for row_idx in range(2, staffing["num_rows"]):
                name = rows.get(row_idx, {}).get(1, "")
                count = rows.get(row_idx, {}).get(2, "")
                if count.isdigit():
                    posts.append((name, int(count)))
            self.assertEqual(len(posts), 14)
            self.assertEqual(sum(count for _name, count in posts), 76)
            self.assertEqual(verify_manifest(output / "manifest.json")["status"], "pass")


if __name__ == "__main__":
    unittest.main()
