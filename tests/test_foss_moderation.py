import json
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from ops.publish_foss_moderation import parse_ids, update

class FossModerationTest(unittest.TestCase):
    def test_normalization_and_explicit_empty(self):
        self.assertEqual(parse_ids('["Owner/Repo","owner/repo","pending:org.example.app"]'),
                         ["owner/repo", "pending:org.example.app"])
        self.assertEqual(parse_ids("[]"), [])
        for invalid in ("", "null", "{}", "[null]", '["private reason"]', '[""]'):
            with self.assertRaises((ValueError, TypeError)):
                parse_ids(invalid)

    def test_only_policy_and_generation_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "catalog.json"
            original = {"schemaVersion": 1, "generatedAt": "old", "apps": [{"package":"org.example.app"}],
                        "providers":[{"package":"org.example.provider"}], "futureField":{"x":1}}
            p.write_text(json.dumps(original))
            at = datetime(2026, 12, 29, tzinfo=timezone.utc)
            self.assertTrue(update(p, ["owner/repo"], at))
            output = json.loads(p.read_text())
            self.assertEqual(output.pop("moderation"), {"schemaVersion":1,"blockedAppIds":["owner/repo"]})
            self.assertEqual(output.pop("generatedAt"), at.isoformat())
            original.pop("generatedAt")
            self.assertEqual(output, original)
            previous = p.read_bytes()
            self.assertFalse(update(p, ["owner/repo"]))
            self.assertEqual(previous,p.read_bytes())

    def test_existing_catalog_writers_preserve_policy(self):
        from ops.full_scan_writer import merge_catalog
        from ops.private_catalog_writer import targeted_release_patch
        from discovery_batch import merge_public
        before = {"schemaVersion":1, "generatedAt":"old",
                  "apps":[{"package":"org.example.app","repository":"owner/repo"}],
                  "providers":[], "moderation":{"schemaVersion":1,"blockedAppIds":["owner/repo"]}}
        candidate = {k:v for k,v in before.items() if k != "moderation"}
        for result in (merge_catalog(before,candidate)[0],
                       targeted_release_patch(before,candidate,{"owner/repo"})[0],
                       merge_public(before,candidate,{"owner/repo"})[0]):
            self.assertEqual(result["moderation"],before["moderation"])
