from __future__ import annotations

import html
import re
import unicodedata
from pathlib import Path

from .renderer import DoclingMarkdownRenderer, _clean_text


def _norm(value: str) -> str:
    value = html.unescape(value or "")
    value = value.replace("<br>", "").replace("<br/>", "").replace("<br />", "")
    value = value.replace(r"\|", "|")
    value = unicodedata.normalize("NFKC", value)
    return re.sub(r"\s+", "", value)


def _gate(code: str, name: str, passed: bool, detail: object) -> dict:
    return {
        "gate": code,
        "name": name,
        "status": "pass" if passed else "fail",
        "detail": detail,
    }


def _preservation_snippets(document: dict, renderer: DoclingMarkdownRenderer) -> list[str]:
    snippets: list[str] = []
    seen: set[str] = set()

    def add(value: str) -> None:
        clean = _clean_text(value)
        normalized = _norm(clean)
        if clean and normalized and normalized not in seen:
            seen.add(normalized)
            snippets.append(clean)

    for item in document.get("texts", []):
        add(item.get("text", ""))

    for table_index, table in enumerate(document.get("tables", [])):
        table_ref = table.get("self_ref", f"#/tables/{table_index}")
        for cell in table.get("data", {}).get("table_cells", []):
            row = int(cell.get("start_row_offset_idx", 0))
            col = int(cell.get("start_col_offset_idx", 0))
            # Rich host cells contain flattened copies of their children. Their
            # leaf text items are checked independently, so skip the duplicate.
            if (table_ref, row, col) in renderer.rich_cells:
                continue
            add(cell.get("text", ""))
    return snippets


def _has_table_ancestor(document: dict, table: dict) -> bool:
    """Distinguish a table in a body section group from a true nested table."""
    parent_ref = table.get("parent", {}).get("$ref", "")
    visited: set[str] = set()
    while parent_ref and parent_ref not in visited:
        visited.add(parent_ref)
        if parent_ref.startswith("#/tables/"):
            return True
        if parent_ref == "#/body":
            return False
        match = re.fullmatch(r"#/groups/(\d+)", parent_ref)
        if not match:
            return False
        group = document.get("groups", [])[int(match.group(1))]
        parent_ref = group.get("parent", {}).get("$ref", "")
    return False


def build_qa_report(
    *,
    source: Path,
    source_sha256: str,
    conversion_status: str,
    document: dict,
    renderer: DoclingMarkdownRenderer,
    native_markdown: str,
    optimized_markdown: str,
    expectations: dict | None = None,
) -> dict:
    expectations = expectations or {}
    tables = document.get("tables", [])
    index = renderer.table_index
    table_refs = {table.get("self_ref", f"#/tables/{i}") for i, table in enumerate(tables)}
    indexed_refs = {item["docling_ref"] for item in index}
    nested_refs = {
        table.get("self_ref", f"#/tables/{i}")
        for i, table in enumerate(tables)
        if _has_table_ancestor(document, table)
    }
    indexed_nested = {item["docling_ref"] for item in index if "." in item["table_path"]}
    paths = [item["table_path"] for item in index]

    snippets = _preservation_snippets(document, renderer)
    optimized_norm = _norm(optimized_markdown)
    missing = [snippet for snippet in snippets if _norm(snippet) not in optimized_norm]
    preservation_ratio = 1.0 if not snippets else (len(snippets) - len(missing)) / len(snippets)

    nested_title_counts = []
    for item in index:
        if "." not in item["table_path"]:
            continue
        title = item.get("title", "")
        if title and not title.startswith("表 "):
            nested_title_counts.append(
                {
                    "table_path": item["table_path"],
                    "title": title,
                    "native_count": native_markdown.count(title),
                    "optimized_count": optimized_markdown.count(title),
                }
            )

    expected_tables = expectations.get("table_count")
    expected_nested = expectations.get("nested_table_count")
    expected_paths = set(expectations.get("paths") or [])
    expectation_issues = []
    if expected_tables is not None and len(tables) != expected_tables:
        expectation_issues.append(f"table_count expected {expected_tables}, got {len(tables)}")
    if expected_nested is not None and len(nested_refs) != expected_nested:
        expectation_issues.append(
            f"nested_table_count expected {expected_nested}, got {len(nested_refs)}"
        )
    missing_paths = sorted(expected_paths - set(paths))
    if missing_paths:
        expectation_issues.append(f"missing table paths: {missing_paths}")

    gates = [
        _gate("Q00", "source registered", source.is_file() and len(source_sha256) == 64,
              {"path": str(source), "sha256": source_sha256}),
        _gate("Q01", "Docling conversion succeeded", conversion_status == "success",
              {"conversion_status": conversion_status}),
        _gate("Q02", "Docling JSON valid", document.get("schema_name") == "DoclingDocument",
              {"schema_name": document.get("schema_name"), "version": document.get("version")}),
        _gate("Q03", "Markdown outputs nonempty", bool(native_markdown.strip()) and bool(optimized_markdown.strip()),
              {"native_chars": len(native_markdown), "optimized_chars": len(optimized_markdown)}),
        _gate("Q04", "all tables indexed", table_refs == indexed_refs,
              {"document_tables": len(table_refs), "indexed_tables": len(indexed_refs),
               "orphan_refs": sorted(table_refs - indexed_refs)}),
        _gate("Q05", "nested tables recursively indexed", nested_refs == indexed_nested,
              {"document_nested": len(nested_refs), "indexed_nested": len(indexed_nested),
               "missing_nested_refs": sorted(nested_refs - indexed_nested)}),
        _gate("Q06", "text preservation", preservation_ratio >= 0.995,
              {"ratio": round(preservation_ratio, 6), "checked": len(snippets),
               "missing_count": len(missing), "missing_samples": missing[:10]}),
        _gate("Q07", "table paths unique", len(paths) == len(set(paths)),
              {"paths": paths}),
        _gate("Q08", "user expectations", not expectation_issues,
              {"expectations": expectations, "issues": expectation_issues}),
    ]
    status = "pass" if all(gate["status"] == "pass" for gate in gates) else "fail"
    return {
        "schema_version": "docling-plus-qa.v1",
        "status": status,
        "scope": "conversion_package_only",
        "disclaimer": "A passing conversion package is not a tender intake release or submission receipt.",
        "metrics": {
            "table_count": len(tables),
            "nested_table_count": len(nested_refs),
            "record_layout_count": sum(item["render_mode"] == "record" for item in index),
            "grid_layout_count": sum(item["render_mode"] == "grid" for item in index),
            "text_preservation_ratio": round(preservation_ratio, 6),
            "nested_title_counts": nested_title_counts,
        },
        "gates": gates,
    }
