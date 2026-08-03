from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


WEB_READY = all(
    importlib.util.find_spec(name) is not None
    for name in ("fastapi", "httpx", "multipart")
)


@unittest.skipUnless(WEB_READY, "未安装 web 测试依赖")
class WebAppTests(unittest.TestCase):
    def test_upload_download_and_cleanup(self) -> None:
        from fastapi.testclient import TestClient

        from docling_plus.webapp import create_app

        def fake_converter(source: Path, output: Path) -> dict:
            output.mkdir(parents=True)
            (output / "document.docling.json").write_text("{}", encoding="utf-8")
            (output / "document.native.md").write_text("native", encoding="utf-8")
            (output / "document.optimized.md").write_text("optimized", encoding="utf-8")
            (output / "table-index.json").write_text("{}", encoding="utf-8")
            qa = {
                "status": "pass",
                "metrics": {
                    "table_count": 2,
                    "nested_table_count": 1,
                    "record_layout_count": 1,
                    "text_preservation_ratio": 1.0,
                },
                "gates": [{"gate": "Q00", "name": "source registered", "status": "pass"}],
            }
            (output / "qa-report.json").write_text(json.dumps(qa), encoding="utf-8")
            (output / "manifest.json").write_text("{}", encoding="utf-8")
            return {"status": "pass"}

        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(
                converter=fake_converter,
                workspace_root=Path(tmp),
                max_upload_bytes=1024,
            )
            with TestClient(app) as client:
                self.assertEqual(client.get("/").status_code, 200)
                response = client.post(
                    "/api/convert",
                    files={"file": ("sample.docx", b"fixture", "application/octet-stream")},
                )
                self.assertEqual(response.status_code, 200)
                result = response.json()
                self.assertEqual(result["status"], "pass")
                self.assertEqual(result["metrics"]["nested_table_count"], 1)
                job_id = result["job_id"]
                markdown = client.get(result["downloads"]["markdown"])
                self.assertEqual(markdown.text, "optimized")
                package = client.get(result["downloads"]["package"])
                self.assertEqual(package.status_code, 200)
                self.assertEqual(package.headers["content-type"], "application/zip")
                self.assertEqual(client.delete(f"/api/jobs/{job_id}").status_code, 200)
                self.assertEqual(client.get(f"/api/jobs/{job_id}").status_code, 404)

    def test_rejects_unsupported_and_oversized_uploads(self) -> None:
        from fastapi.testclient import TestClient

        from docling_plus.webapp import create_app

        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(
                converter=lambda _source, _output: {"status": "pass"},
                workspace_root=Path(tmp),
                max_upload_bytes=4,
            )
            with TestClient(app) as client:
                unsupported = client.post(
                    "/api/convert",
                    files={"file": ("sample.exe", b"x", "application/octet-stream")},
                )
                self.assertEqual(unsupported.status_code, 415)
                oversized = client.post(
                    "/api/convert",
                    files={"file": ("sample.docx", b"12345", "application/octet-stream")},
                )
                self.assertEqual(oversized.status_code, 413)


if __name__ == "__main__":
    unittest.main()
