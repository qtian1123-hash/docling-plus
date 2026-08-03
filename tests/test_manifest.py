from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from docling_plus.converter import verify_manifest
from docling_plus.hashing import sha256_file


class ManifestTests(unittest.TestCase):
    def test_verify_detects_artifact_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.docx"
            artifact = root / "document.optimized.md"
            source.write_bytes(b"source")
            artifact.write_text("ok", encoding="utf-8")
            manifest = {
                "source": {"path": str(source), "sha256": sha256_file(source)},
                "artifacts": [{"path": artifact.name, "bytes": artifact.stat().st_size,
                               "sha256": sha256_file(artifact)}],
            }
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            self.assertEqual(verify_manifest(manifest_path)["status"], "pass")
            artifact.write_text("changed", encoding="utf-8")
            result = verify_manifest(manifest_path)
            self.assertEqual(result["status"], "fail")
            self.assertTrue(any("mismatch" in issue for issue in result["issues"]))


if __name__ == "__main__":
    unittest.main()
