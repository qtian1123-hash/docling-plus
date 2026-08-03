from __future__ import annotations

import json
import os
import platform
import sys
import tempfile
import time
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

from .hashing import artifact_entry, sha256_file
from .qa import build_qa_report
from .renderer import DoclingMarkdownRenderer


ARTIFACT_NAMES = {
    "docling_json": "document.docling.json",
    "native_markdown": "document.native.md",
    "optimized_markdown": "document.optimized.md",
    "table_index": "table-index.json",
    "qa_report": "qa-report.json",
    "manifest": "manifest.json",
}


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _artifact_paths(root: Path) -> dict[str, Path]:
    return {key: root / name for key, name in ARTIFACT_NAMES.items()}


def _preflight(output_dir: Path, force: bool) -> None:
    if output_dir.exists() and not output_dir.is_dir():
        raise FileExistsError(f"output path is not a directory: {output_dir}")
    paths = _artifact_paths(output_dir)
    conflicts = [path for path in paths.values() if path.exists()]
    if conflicts and not force:
        joined = ", ".join(str(path) for path in conflicts)
        raise FileExistsError(f"output artifacts already exist; use --force to replace: {joined}")


def _commit_package(staging_dir: Path, output_dir: Path, force: bool) -> None:
    # Re-check immediately before the commit so another process cannot create a
    # known artifact during a long conversion and have it replaced silently.
    _preflight(output_dir, force)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = _artifact_paths(staging_dir)
    # The manifest is the completion marker and must always be committed last.
    for key in (*[key for key in ARTIFACT_NAMES if key != "manifest"], "manifest"):
        os.replace(paths[key], output_dir / ARTIFACT_NAMES[key])


def convert_document(
    source: Path | str,
    output_dir: Path | str,
    *,
    force: bool = False,
    long_cell_threshold: int = 240,
    expectations: dict | None = None,
    max_num_pages: int = sys.maxsize,
    max_file_size: int = sys.maxsize,
) -> dict:
    source = Path(source).expanduser().resolve()
    output_dir = Path(output_dir).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"source file not found: {source}")
    _preflight(output_dir, force)
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    source_sha256 = sha256_file(source)
    started_at = datetime.now(timezone.utc)
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(
        prefix=f".{output_dir.name}.docling-plus-", dir=output_dir.parent
    ) as temporary:
        staging_dir = Path(temporary)
        paths = _artifact_paths(staging_dir)

        from docling.document_converter import DocumentConverter

        converter = DocumentConverter()
        result = converter.convert(
            source,
            raises_on_error=True,
            max_num_pages=max_num_pages,
            max_file_size=max_file_size,
        )
        conversion_status = getattr(result.status, "value", str(result.status))
        document = result.document
        document.save_as_json(paths["docling_json"])
        document.save_as_markdown(paths["native_markdown"])

        payload = json.loads(paths["docling_json"].read_text(encoding="utf-8"))
        native_markdown = paths["native_markdown"].read_text(encoding="utf-8")
        renderer = DoclingMarkdownRenderer(payload, long_cell_threshold=long_cell_threshold)
        optimized_markdown = renderer.render()
        paths["optimized_markdown"].write_text(optimized_markdown, encoding="utf-8")
        _write_json(
            paths["table_index"],
            {
                "schema_version": "docling-plus-table-index.v1",
                "source_json": ARTIFACT_NAMES["docling_json"],
                "tables": sorted(
                    renderer.table_index,
                    key=lambda item: tuple(int(part) for part in item["table_path"].split(".")),
                ),
            },
        )

        qa_report = build_qa_report(
            source=source,
            source_sha256=source_sha256,
            conversion_status=conversion_status,
            document=payload,
            renderer=renderer,
            native_markdown=native_markdown,
            optimized_markdown=optimized_markdown,
            expectations=expectations,
        )
        _write_json(paths["qa_report"], qa_report)

        elapsed = time.perf_counter() - started
        artifact_keys = [
            "docling_json", "native_markdown", "optimized_markdown", "table_index", "qa_report"
        ]
        manifest = {
            "schema_version": "docling-plus-manifest.v1",
            "package_status": qa_report["status"],
            "scope": "conversion_package_only",
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source": {
                "path": str(source),
                "name": source.name,
                "suffix": source.suffix.lower(),
                "bytes": source.stat().st_size,
                "sha256": source_sha256,
            },
            "runtime": {
                "docling_plus": "0.1.0",
                "docling": version("docling"),
                "python": platform.python_version(),
                "platform": platform.platform(),
            },
            "options": {
                "long_cell_threshold": long_cell_threshold,
                "max_num_pages": max_num_pages,
                "max_file_size": max_file_size,
                "expectations": expectations or {},
            },
            "timing": {
                "started_at": started_at.isoformat(timespec="seconds"),
                "elapsed_seconds": round(elapsed, 3),
            },
            "artifacts": [artifact_entry(paths[key], staging_dir) for key in artifact_keys],
        }
        _write_json(paths["manifest"], manifest)
        _commit_package(staging_dir, output_dir, force)
    return {
        "status": qa_report["status"],
        "output_dir": str(output_dir),
        "manifest": str(output_dir / ARTIFACT_NAMES["manifest"]),
        "qa_report": str(output_dir / ARTIFACT_NAMES["qa_report"]),
        "metrics": qa_report["metrics"],
    }


def render_docling_json(
    input_json: Path | str,
    output_markdown: Path | str,
    *,
    index_output: Path | str | None = None,
    long_cell_threshold: int = 240,
) -> dict:
    input_json = Path(input_json).expanduser().resolve()
    output_markdown = Path(output_markdown).expanduser().resolve()
    payload = json.loads(input_json.read_text(encoding="utf-8"))
    renderer = DoclingMarkdownRenderer(payload, long_cell_threshold=long_cell_threshold)
    text = renderer.render()
    output_markdown.parent.mkdir(parents=True, exist_ok=True)
    output_markdown.write_text(text, encoding="utf-8")
    result = {"output": str(output_markdown), "chars": len(text), "tables": len(renderer.table_index)}
    if index_output:
        index_path = Path(index_output).expanduser().resolve()
        index_path.parent.mkdir(parents=True, exist_ok=True)
        _write_json(
            index_path,
            {"schema_version": "docling-plus-table-index.v1", "source_json": str(input_json),
             "tables": renderer.table_index},
        )
        result["index"] = str(index_path)
    return result


def verify_manifest(manifest_path: Path | str, *, check_source: bool = True) -> dict:
    manifest_path = Path(manifest_path).expanduser().resolve()
    root = manifest_path.parent
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    issues: list[str] = []
    checked = 0
    for artifact in manifest.get("artifacts", []):
        path = root / artifact["path"]
        if not path.is_file():
            issues.append(f"missing artifact: {artifact['path']}")
            continue
        checked += 1
        if path.stat().st_size != artifact["bytes"]:
            issues.append(f"size mismatch: {artifact['path']}")
        if sha256_file(path) != artifact["sha256"]:
            issues.append(f"sha256 mismatch: {artifact['path']}")
    if check_source:
        source = Path(manifest.get("source", {}).get("path", ""))
        if not source.is_file():
            issues.append(f"source unavailable: {source}")
        elif sha256_file(source) != manifest.get("source", {}).get("sha256"):
            issues.append(f"source sha256 mismatch: {source}")
    return {
        "status": "pass" if not issues else "fail",
        "manifest": str(manifest_path),
        "checked_artifacts": checked,
        "source_checked": check_source,
        "issues": issues,
    }
