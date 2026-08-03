from __future__ import annotations


def cell(row: int, col: int, text: str, row_span: int = 1, col_span: int = 1) -> dict:
    return {
        "row_span": row_span,
        "col_span": col_span,
        "start_row_offset_idx": row,
        "end_row_offset_idx": row + row_span,
        "start_col_offset_idx": col,
        "end_col_offset_idx": col + col_span,
        "text": text,
    }


def nested_document() -> dict:
    return {
        "schema_name": "DoclingDocument",
        "version": "test",
        "body": {"children": [{"$ref": "#/texts/0"}, {"$ref": "#/tables/0"}]},
        "texts": [
            {"self_ref": "#/texts/0", "text": "3.人员要求"},
            {"self_ref": "#/texts/1", "text": "嵌套表之前的要求。"},
            {"self_ref": "#/texts/2", "text": "嵌套表之后的要求。"},
            {"self_ref": "#/texts/3", "text": "1、负责总体协调。"},
            {"self_ref": "#/texts/4", "text": "2、负责员工晨检。"},
        ],
        "groups": [
            {
                "self_ref": "#/groups/0",
                "parent": {"$ref": "#/tables/0"},
                "name": "rich_cell_group_1_1_1",
                "children": [
                    {"$ref": "#/texts/1"},
                    {"$ref": "#/tables/1"},
                    {"$ref": "#/texts/2"},
                ],
            },
            {
                "self_ref": "#/groups/1",
                "parent": {"$ref": "#/tables/1"},
                "name": "rich_cell_group_2_3_2",
                "children": [{"$ref": "#/texts/3"}, {"$ref": "#/texts/4"}],
            },
        ],
        "tables": [
            {
                "self_ref": "#/tables/0",
                "parent": {"$ref": "#/body"},
                "children": [{"$ref": "#/groups/0"}],
                "data": {
                    "num_rows": 2,
                    "num_cols": 2,
                    "table_cells": [
                        cell(0, 0, "技术要求名称"),
                        cell(0, 1, "技术参数与性能指标"),
                        cell(1, 0, "人员要求"),
                        cell(1, 1, "重复的扁平岗位设置与岗位职责"),
                    ],
                },
            },
            {
                "self_ref": "#/tables/1",
                "parent": {"$ref": "#/groups/0"},
                "children": [{"$ref": "#/groups/1"}],
                "data": {
                    "num_rows": 3,
                    "num_cols": 4,
                    "table_cells": [
                        cell(0, 0, "岗位设置与岗位职责", col_span=4),
                        cell(1, 0, "序号"),
                        cell(1, 1, "岗位名称"),
                        cell(1, 2, "人数"),
                        cell(1, 3, "岗位职责与要求"),
                        cell(2, 0, "1"),
                        cell(2, 1, "项目经理"),
                        cell(2, 2, "1"),
                        cell(2, 3, "1、负责总体协调。\n2、负责员工晨检。"),
                    ],
                },
            },
        ],
    }
