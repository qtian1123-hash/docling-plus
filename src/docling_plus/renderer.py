#!/usr/bin/env python3
"""Render DoclingDocument JSON as intake-friendly Markdown.

Docling preserves nested DOCX tables in JSON, but its native Markdown serializer
flattens a nested table into the host cell.  The result duplicates content, loses
cell boundaries and becomes unreadable for narrow staffing/assessment tables.

This renderer keeps document order, assigns recursive table paths (9, 9.1,
9.2), replaces rich host cells with their ordered child content, and switches
long/nested tables to a record layout instead of forcing them into a wide GFM
table.  It is a derived human-review view; the Docling JSON remains the machine
source for this path.
"""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path
from typing import Iterable


_RICH_CELL_RE = re.compile(r"^rich_cell_group_\d+_(\d+)_(\d+)$")
_HEADER_EXACT = {
    "序号", "岗位名称", "人数", "岗位职责与要求", "考核项目", "扣分", "得分",
    "技术要求名称", "技术参数与性能指标", "商务要求名称", "商务要求内容",
    "评审内容分类", "评审内容", "具体标准和要求", "分值", "客观/主观", "符号标识",
    "审查内容", "具体标准和要求", "关联投标（响应）文件格式文件",
}
_HEADER_ENDINGS = ("名称", "内容", "项目", "分值", "要求", "职责", "说明", "得分", "扣分", "分类", "单位", "标识", "标准")


def _ref_parts(ref: str) -> tuple[str, int]:
    match = re.fullmatch(r"#/([^/]+)/(\d+)", ref)
    if not match:
        raise ValueError(f"unsupported Docling reference: {ref}")
    return match.group(1), int(match.group(2))


def _clean_text(value: str) -> str:
    value = html.unescape(value or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in value.split("\n")]
    return "\n".join(line for line in lines if line).strip()


def _inline(value: str) -> str:
    return _clean_text(value).replace("|", r"\|").replace("\n", "<br>") or " "


def _block(value: str) -> str:
    """Preserve source line breaks as visible Markdown hard breaks."""
    return _clean_text(value).replace("\n", "  \n")


def _source_row(values: Iterable[str]) -> str:
    text = " | ".join(_clean_text(v).replace("\n", " ") for v in values).strip()
    # HTML comments cannot contain a double hyphen. Preserve the text without
    # making an invalid comment; this only affects unusual punctuation runs.
    return text.replace("--", "- -")


class DoclingMarkdownRenderer:
    def __init__(self, document: dict, long_cell_threshold: int = 240):
        if document.get("schema_name") != "DoclingDocument":
            raise ValueError("input is not a DoclingDocument JSON payload")
        self.document = document
        self.long_cell_threshold = long_cell_threshold
        self.table_paths: dict[str, str] = {}
        self.table_index: list[dict] = []
        self.rich_cells: dict[tuple[str, int, int], str] = {}
        self._map_rich_cells()
        self._assign_table_paths()

    def resolve(self, ref: str) -> dict:
        collection, index = _ref_parts(ref)
        if collection == "body":
            return self.document["body"]
        return self.document[collection][index]

    def _map_rich_cells(self) -> None:
        for group in self.document.get("groups", []):
            match = _RICH_CELL_RE.match(group.get("name", ""))
            parent_ref = group.get("parent", {}).get("$ref", "")
            if not match or not parent_ref.startswith("#/tables/"):
                continue
            col_idx, row_idx = map(int, match.groups())
            self.rich_cells[(parent_ref, row_idx, col_idx)] = group["self_ref"]

    def _tables_in_group(self, group_ref: str) -> Iterable[str]:
        group = self.resolve(group_ref)
        for child in group.get("children", []):
            ref = child.get("$ref", "")
            if ref.startswith("#/tables/"):
                yield ref
            elif ref.startswith("#/groups/"):
                yield from self._tables_in_group(ref)

    def _direct_nested_tables(self, table_ref: str) -> list[str]:
        table = self.resolve(table_ref)
        refs: list[str] = []
        for child in table.get("children", []):
            ref = child.get("$ref", "")
            if ref.startswith("#/groups/"):
                refs.extend(self._tables_in_group(ref))
        return refs

    def _assign_nested(self, table_ref: str, parent_path: str) -> None:
        for index, nested_ref in enumerate(self._direct_nested_tables(table_ref), 1):
            path = f"{parent_path}.{index}"
            self.table_paths[nested_ref] = path
            self._assign_nested(nested_ref, path)

    def _assign_table_paths(self) -> None:
        top_index = 0
        for child in self.document.get("body", {}).get("children", []):
            ref = child.get("$ref", "")
            if ref.startswith("#/tables/"):
                top_refs = [ref]
            elif ref.startswith("#/groups/"):
                # Section/list groups may sit between the document body and a
                # top-level table. They do not make that table a nested table.
                top_refs = list(self._tables_in_group(ref))
            else:
                top_refs = []
            for table_ref in top_refs:
                top_index += 1
                path = str(top_index)
                self.table_paths[table_ref] = path
                self._assign_nested(table_ref, path)

    def _grid(self, table_ref: str) -> tuple[list[list[str]], list[list[dict | None]]]:
        data = self.resolve(table_ref).get("data", {})
        rows = int(data.get("num_rows", 0))
        cols = int(data.get("num_cols", 0))
        values = [["" for _ in range(cols)] for _ in range(rows)]
        cells: list[list[dict | None]] = [[None for _ in range(cols)] for _ in range(rows)]
        for cell in data.get("table_cells", []):
            row = int(cell.get("start_row_offset_idx", 0))
            col = int(cell.get("start_col_offset_idx", 0))
            if 0 <= row < rows and 0 <= col < cols:
                values[row][col] = _clean_text(cell.get("text", ""))
                cells[row][col] = cell
        return values, cells

    def _header_row(self, values: list[list[str]]) -> int:
        if not values:
            return 0
        candidates = []
        for row_idx, row in enumerate(values[:5]):
            nonempty = [value for value in row if value]
            hint_score = sum(
                value in _HEADER_EXACT or (len(value) <= 12 and value.endswith(_HEADER_ENDINGS))
                for value in nonempty
            )
            candidates.append((hint_score, len(nonempty), -row_idx, row_idx))
        best = max(candidates)
        if best[0] >= 2:
            return best[3]
        for row_idx, row in enumerate(values):
            if sum(bool(value) for value in row) >= 2:
                return row_idx
        return 0

    def _title(self, values: list[list[str]], header_row: int, path: str) -> str:
        title_parts: list[str] = []
        for row in values[:header_row]:
            for value in row:
                if value and value not in title_parts:
                    title_parts.append(value)
        if title_parts:
            title = " / ".join(title_parts)
            return title[:120] + ("…" if len(title) > 120 else "")
        return f"表 {path}"

    def _has_nested(self, table_ref: str) -> bool:
        return bool(self._direct_nested_tables(table_ref))

    def _mode(self, table_ref: str, values: list[list[str]]) -> str:
        longest = max((len(value) for row in values for value in row), default=0)
        nested = "." in self.table_paths[table_ref]
        if nested or self._has_nested(table_ref) or longest > self.long_cell_threshold:
            return "record"
        return "grid"

    def _record_name(self, headers: list[str], row: list[str], ordinal: int) -> tuple[str, set[int]]:
        serial_idx = next((i for i, h in enumerate(headers) if "序号" in h), None)
        name_idx = next(
            (
                i
                for i, h in enumerate(headers)
                if re.search(r"岗位名称|考核项目|技术要求名称|商务要求名称|评审内容$|审查内容$|项目名称", h)
                and "分类" not in h
            ),
            None,
        )
        used: set[int] = set()
        serial = row[serial_idx].strip() if serial_idx is not None and serial_idx < len(row) else ""
        name = row[name_idx].strip() if name_idx is not None and name_idx < len(row) else ""
        if serial:
            used.add(serial_idx)  # type: ignore[arg-type]
        if name:
            used.add(name_idx)  # type: ignore[arg-type]
        if serial and name:
            return f"{serial}｜{name}", used
        if name:
            return name, used
        if serial:
            return f"第 {serial} 项", used
        return f"第 {ordinal} 行", used

    def _render_text(self, value: str) -> list[str]:
        value = _clean_text(value)
        if not value:
            return []
        return [_block(value), ""]

    def _render_group(self, group_ref: str, level: int) -> list[str]:
        lines: list[str] = []
        previous_text = ""
        for child in self.resolve(group_ref).get("children", []):
            ref = child.get("$ref", "")
            if ref.startswith("#/texts/"):
                text = _clean_text(self.resolve(ref).get("text", ""))
                if text and text != previous_text:
                    lines.extend([_block(text), ""])
                    previous_text = text
            elif ref.startswith("#/tables/"):
                lines.extend(self._render_table(ref, level))
            elif ref.startswith("#/groups/"):
                lines.extend(self._render_group(ref, level))
        return lines

    def _render_grid(self, table_ref: str, path: str, values: list[list[str]],
                     header_row: int, title: str, level: int) -> list[str]:
        heading = "#" * min(level, 6)
        lines = [f"{heading} 表 {path}｜{title}", "", f"<!-- table_path: {path}; docling_ref: {table_ref} -->"]
        headers = values[header_row]
        source_header = _source_row(headers)
        if source_header:
            lines.extend([f"<!-- source_header: {source_header} -->", ""])
        lines.append("| " + " | ".join(_inline(v) for v in headers) + " |")
        lines.append("| " + " | ".join("---" for _ in headers) + " |")
        for row in values[header_row + 1 :]:
            lines.append("| " + " | ".join(_inline(v) for v in row) + " |")
        lines.extend(["", ""])
        return lines

    def _render_record(self, table_ref: str, path: str, values: list[list[str]],
                       header_row: int, title: str, level: int) -> list[str]:
        heading = "#" * min(level, 6)
        record_heading = "#" * min(level + 1, 6)
        lines = [f"{heading} 表 {path}｜{title}", "", f"<!-- table_path: {path}; docling_ref: {table_ref} -->", ""]
        headers = values[header_row]
        source_header = _source_row(headers)
        if source_header:
            lines.extend([f"<!-- source_header: {source_header} -->", ""])
        has_nested = self._has_nested(table_ref)
        for ordinal, row in enumerate(values[header_row + 1 :], 1):
            if not any(row):
                continue
            source_row = _source_row(row)
            # The host cell text already contains a flattened copy of child
            # tables. Do not retain that duplicate, even in a hidden comment.
            if source_row and not has_nested:
                lines.extend([f"<!-- source_row: {source_row} -->", ""])
            name, used = self._record_name(headers, row, ordinal)
            lines.extend([f"{record_heading} {name}", ""])
            for col_idx, value in enumerate(row):
                group_ref = self.rich_cells.get((table_ref, header_row + ordinal, col_idx))
                if col_idx in used and not group_ref:
                    continue
                label = headers[col_idx] if col_idx < len(headers) and headers[col_idx] else f"第{col_idx + 1}列"
                if group_ref:
                    lines.extend([f"**{label}**", ""])
                    lines.extend(self._render_group(group_ref, min(level + 1, 6)))
                elif value:
                    clean = _clean_text(value)
                    if "\n" in clean or len(clean) > 100:
                        lines.extend([f"**{label}**", "", _block(clean), ""])
                    else:
                        lines.extend([f"- **{label}**：{clean}", ""])
            lines.append("")
        return lines

    def _render_table(self, table_ref: str, level: int = 2) -> list[str]:
        path = self.table_paths[table_ref]
        values, _cells = self._grid(table_ref)
        header_row = self._header_row(values)
        title = self._title(values, header_row, path)
        mode = self._mode(table_ref, values)
        entry = {
            "table_path": path,
            "docling_ref": table_ref,
            "parent_ref": self.resolve(table_ref).get("parent", {}).get("$ref"),
            "rows": len(values),
            "cols": len(values[0]) if values else 0,
            "render_mode": mode,
            "title": title,
        }
        if entry not in self.table_index:
            self.table_index.append(entry)
        if mode == "record":
            return self._render_record(table_ref, path, values, header_row, title, level)
        return self._render_grid(table_ref, path, values, header_row, title, level)

    def render(self) -> str:
        lines = [
            "<!-- derived_view: docling-json-intake-markdown.v1 -->",
            "<!-- Do not treat this human-review view as an intake release receipt. -->",
            "",
        ]
        for child in self.document.get("body", {}).get("children", []):
            ref = child.get("$ref", "")
            if ref.startswith("#/texts/"):
                lines.extend(self._render_text(self.resolve(ref).get("text", "")))
            elif ref.startswith("#/tables/"):
                lines.extend(self._render_table(ref, 2))
            elif ref.startswith("#/groups/"):
                lines.extend(self._render_group(ref, 2))
        while lines and not lines[-1]:
            lines.pop()
        return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Render Docling JSON with recursive, readable tables")
    parser.add_argument("input", type=Path, help="DoclingDocument JSON")
    parser.add_argument("-o", "--output", type=Path, required=True, help="output Markdown")
    parser.add_argument("--index-output", type=Path, help="optional table path/index JSON")
    parser.add_argument("--long-cell-threshold", type=int, default=240)
    args = parser.parse_args()

    payload = json.loads(args.input.read_text(encoding="utf-8"))
    renderer = DoclingMarkdownRenderer(payload, long_cell_threshold=args.long_cell_threshold)
    markdown = renderer.render()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(markdown, encoding="utf-8")
    if args.index_output:
        args.index_output.parent.mkdir(parents=True, exist_ok=True)
        args.index_output.write_text(
            json.dumps(
                {
                    "schema_version": "docling-table-index.v1",
                    "source_json": str(args.input.resolve()),
                    "tables": sorted(
                        renderer.table_index,
                        key=lambda item: tuple(int(part) for part in item["table_path"].split(".")),
                    ),
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    print(
        f"[docling-md] {args.output} | {len(markdown)} chars | "
        f"{len(renderer.table_index)} tables"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
