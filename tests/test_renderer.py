from __future__ import annotations

import unittest

from docling_plus.renderer import DoclingMarkdownRenderer

from fixture_docling import nested_document


class RendererTests(unittest.TestCase):
    def test_nested_table_becomes_record_layout_without_flattened_duplicate(self) -> None:
        renderer = DoclingMarkdownRenderer(nested_document(), long_cell_threshold=40)
        output = renderer.render()
        self.assertIn("表 1.1｜岗位设置与岗位职责", output)
        self.assertIn("#### 1｜项目经理", output)
        self.assertIn("- **人数**：1", output)
        self.assertIn("1、负责总体协调。", output)
        self.assertIn("2、负责员工晨检。", output)
        self.assertNotIn("重复的扁平岗位设置与岗位职责", output)
        self.assertEqual(output.count("岗位设置与岗位职责"), 1)
        self.assertEqual(renderer.table_paths["#/tables/0"], "1")
        self.assertEqual(renderer.table_paths["#/tables/1"], "1.1")

    def test_table_index_has_unique_recursive_paths(self) -> None:
        renderer = DoclingMarkdownRenderer(nested_document())
        renderer.render()
        paths = [item["table_path"] for item in renderer.table_index]
        self.assertEqual(paths, ["1", "1.1"])
        self.assertEqual(len(paths), len(set(paths)))

    def test_body_section_group_does_not_turn_table_into_nested_table(self) -> None:
        document = nested_document()
        document["groups"].append(
            {
                "self_ref": "#/groups/2",
                "parent": {"$ref": "#/body"},
                "name": "section",
                "children": document["body"]["children"],
            }
        )
        document["body"]["children"] = [{"$ref": "#/groups/2"}]
        document["texts"][0]["parent"] = {"$ref": "#/groups/2"}
        document["tables"][0]["parent"] = {"$ref": "#/groups/2"}
        renderer = DoclingMarkdownRenderer(document)
        output = renderer.render()
        self.assertIn("3.人员要求", output)
        self.assertEqual(renderer.table_paths["#/tables/0"], "1")
        self.assertEqual(renderer.table_paths["#/tables/1"], "1.1")


if __name__ == "__main__":
    unittest.main()
