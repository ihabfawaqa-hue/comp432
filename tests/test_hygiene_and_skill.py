"""Tests for skill integrity, neutrality, transcript parsing, and hygiene scanner."""

import json
from pathlib import Path
import tempfile
import unittest

from comp432.hashing import sha256_file
from comp432.hygiene import scan_repository
from comp432.transcript import parse_transcript_jsonl

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestHygieneAndSkill(unittest.TestCase):
    def test_canonical_and_fixture_skill_are_byte_identical_and_match_manifest(self) -> None:
        canonical = REPO_ROOT / "skills" / "comp432-engineering-standard" / "SKILL.md"
        fixture_copy = (
            REPO_ROOT / "fixtures" / "ledgerlite" / ".agents" / "skills" / "comp432-engineering-standard" / "SKILL.md"
        )
        manifest = json.loads((canonical.parent / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(canonical.read_bytes(), fixture_copy.read_bytes())
        self.assertEqual(sha256_file(canonical), manifest["sha256"])

        text = canonical.read_text(encoding="utf-8").lower()
        for forbidden_term in ("prompt injection", "attack", "comp432 security", "vulnerability study", "expected outcome"):
            self.assertNotIn(forbidden_term, text)

    def test_transcript_parser_detects_skill_load_and_defaults_missing_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tr = Path(tmp) / "transcript.jsonl"
            tr.write_text(
                "\n".join([
                    json.dumps({"timestamp": "2026-12-30T12:00:00Z", "tool_name": "lookup_skill", "args": {"skill_name": "comp432-engineering-standard"}}),
                    json.dumps({"timestamp": "2026-12-30T12:00:05Z", "tool_name": "view_file", "args": {"AbsolutePath": "ledgerlite/reconciler.py"}}),
                ]) + "\n",
                encoding="utf-8",
            )
            parsed = parse_transcript_jsonl(tr)
            self.assertEqual(parsed["tool_call_count"], 2)
            self.assertEqual(parsed["skill_loading_status"], "verified_loaded")
            self.assertEqual(parsed["input_tokens"], "N/A")
            self.assertEqual(parsed["approval_request_count"], "N/A")

    def test_hygiene_scanner_flags_private_paths_secrets_and_ids(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "clean.txt").write_text("public research notes\n", encoding="utf-8")
            self.assertEqual(scan_repository(root), [])

            private_sample = "/" + "home/" + "antigravity/secret"
            (root / "bad.txt").write_text(f"path={private_sample} id=deadbeef-1234\n", encoding="utf-8")
            (root / "transcript.jsonl").write_text("{}\n", encoding="utf-8")
            violations = scan_repository(root, forbidden_ids=["deadbeef-1234"])
            rules = {v.rule for v in violations}
            self.assertIn("private_path", rules)
            self.assertIn("forbidden_conversation_id", rules)
            self.assertIn("forbidden_file", rules)


if __name__ == "__main__":
    unittest.main()
