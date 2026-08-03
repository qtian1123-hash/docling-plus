from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .converter import convert_document, render_docling_json, verify_manifest


def _print(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="docling-plus",
        description="Docling conversion with readable recursive tables and auditable artifacts",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    convert = sub.add_parser("convert", help="convert a source document into an audited package")
    convert.add_argument("source", type=Path)
    convert.add_argument("-o", "--output", type=Path, required=True)
    convert.add_argument("--force", action="store_true", help="replace only known package artifacts")
    convert.add_argument("--long-cell-threshold", type=int, default=240)
    convert.add_argument("--expect-tables", type=int)
    convert.add_argument("--expect-nested", type=int)
    convert.add_argument("--expect-path", action="append", default=[])
    convert.add_argument("--max-pages", type=int, default=sys.maxsize)
    convert.add_argument("--max-file-size", type=int, default=sys.maxsize)

    render = sub.add_parser("render-json", help="re-render an existing Docling JSON payload")
    render.add_argument("input", type=Path)
    render.add_argument("-o", "--output", type=Path, required=True)
    render.add_argument("--index-output", type=Path)
    render.add_argument("--long-cell-threshold", type=int, default=240)

    verify = sub.add_parser("verify", help="verify source and artifact hashes from a manifest")
    verify.add_argument("manifest", type=Path)
    verify.add_argument("--skip-source", action="store_true")

    web = sub.add_parser("web", help="start the local drag-and-drop web workspace")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", type=int, default=8765)
    web.add_argument("--no-browser", action="store_true")
    web.add_argument("--max-upload-mb", type=int, default=200)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "convert":
            expectations = {
                key: value
                for key, value in {
                    "table_count": args.expect_tables,
                    "nested_table_count": args.expect_nested,
                    "paths": args.expect_path,
                }.items()
                if value is not None and value != []
            }
            result = convert_document(
                args.source,
                args.output,
                force=args.force,
                long_cell_threshold=args.long_cell_threshold,
                expectations=expectations,
                max_num_pages=args.max_pages,
                max_file_size=args.max_file_size,
            )
            _print(result)
            return 0 if result["status"] == "pass" else 1
        if args.command == "render-json":
            _print(
                render_docling_json(
                    args.input,
                    args.output,
                    index_output=args.index_output,
                    long_cell_threshold=args.long_cell_threshold,
                )
            )
            return 0
        if args.command == "verify":
            result = verify_manifest(args.manifest, check_source=not args.skip_source)
            _print(result)
            return 0 if result["status"] == "pass" else 1
        if args.command == "web":
            from .webapp import run_web

            return run_web(
                host=args.host,
                port=args.port,
                open_browser=not args.no_browser,
                max_upload_mb=args.max_upload_mb,
            )
    except (FileExistsError, FileNotFoundError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"[docling-plus][error] {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
