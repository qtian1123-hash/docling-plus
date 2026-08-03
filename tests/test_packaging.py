from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docling_plus.converter import ARTIFACT_NAMES, _commit_package, _preflight


class PackagingTests(unittest.TestCase):
    def test_preflight_is_read_only_and_rejects_known_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "package"
            _preflight(output, force=False)
            self.assertFalse(output.exists())
            output.mkdir()
            (output / ARTIFACT_NAMES["optimized_markdown"]).write_text("old", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                _preflight(output, force=False)

    def test_commit_preserves_unrelated_files_and_writes_manifest_last(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            staging = root / "staging"
            output = root / "package"
            staging.mkdir()
            output.mkdir()
            unrelated = output / "keep-me.txt"
            unrelated.write_text("user file", encoding="utf-8")
            for name in ARTIFACT_NAMES.values():
                (staging / name).write_text(name, encoding="utf-8")

            real_replace = os.replace
            with patch("docling_plus.converter.os.replace", wraps=real_replace) as replace:
                _commit_package(staging, output, force=False)

            self.assertEqual(unrelated.read_text(encoding="utf-8"), "user file")
            self.assertEqual(Path(replace.call_args_list[-1].args[0]).name, "manifest.json")
            self.assertTrue(all((output / name).is_file() for name in ARTIFACT_NAMES.values()))


if __name__ == "__main__":
    unittest.main()
