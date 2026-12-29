import copy
import unittest
from ops import package_migration as m

CASE = m.approved_case("service-keeper-2026-12")


def fixtures():
    old = {
        "repository": CASE.repo, "package": CASE.old, "releaseTag": CASE.old_tag,
        "versionCode": "4", "versionName": "1.0.5",
        "apk": {"name": CASE.name, "download": CASE.prefix + CASE.old_tag + "/" + CASE.name,
                "sha256": CASE.old_digest, "signatureStatus": "verified",
                "signerSha256Set": [CASE.old_signers[0]]},
    }
    unrelated = {"repository": "other/project", "package": "org.example.app", "apk": {"name": "unrelated.apk"}}
    state = {"repos": {CASE.repo_id: {"repo": {"name": CASE.repo}, "apps": [old]},
                       "42": {"repo": {"name": "other/project"}, "apps": [unrelated]}},
             "selected": {CASE.old: CASE.repo, "org.example.app": "other/project"},
             "history": [{"unchanged": True}], "other": {"retain": [1, 2]}}
    public = {"apps": [old, unrelated], "providers": [{"package": "org.example.provider"}],
              "schemaVersion": 1, "generatedAt": "2026-12-29T15:25:00+00:00"}
    def asset(name):
        size, digest = CASE.assets[name]
        return {"name": name, "size": size, "sha256": digest,
                "download": CASE.prefix + CASE.tag + "/" + name, "signatureStatus": "verified",
                "signerSha256Set": [CASE.new_signers[0]]}
    new = {"repository": CASE.repo, "package": CASE.new, "releaseTag": CASE.tag, "versionName": "2.2.1",
           "versionCode": "16", "publisherMetadataMatched": True, "shizukuRole": "mandatory",
           "sourceType": "open_source", "publishedAt": "2026-12-28T20:18:11Z",
           "releaseUrl": "https://github.com/" + CASE.repo + "/releases/tag/" + CASE.tag,
           "apk": asset(CASE.name), "variants": [asset(a) for a in CASE.assets if a != CASE.name]}
    row = {"repo": {"name": CASE.repo}, "sourceRef": CASE.tag, "sourceSha": "a"*40,
           "state": "indexed", "retry": False, "apps": [new]}
    return state, public, row


class ApprovedPackageMigration(unittest.TestCase):
    def test_only_one_row_replaced(self):
        state, public, row = fixtures()
        snapshot = copy.deepcopy((state, public, row))
        after_state, after_public = m.migrated(CASE, state, public, row)
        self.assertEqual((state, public, row), snapshot)
        self.assertEqual(after_public["apps"][1:], public["apps"][1:])
        self.assertEqual(after_public["providers"], public["providers"])
        self.assertEqual(after_public["apps"][0]["package"], CASE.new)
        self.assertEqual(after_state["repos"]["42"], state["repos"]["42"])
        self.assertEqual(after_state["history"], state["history"])
        self.assertEqual(after_state["other"], state["other"])
        self.assertEqual(after_state["selected"], {CASE.new: CASE.repo, "org.example.app": "other/project"})
        self.assertEqual(after_state["repos"][CASE.repo_id]["apps"], row["apps"])

    def test_reject_wrong_baselines(self):
        for key, value in (("package", "other.app"), ("releaseTag", "v1.0.6"),
                           ("repository", "other/Service-Keeper"), ("versionCode", "5")):
            state, public, row = fixtures()
            public["apps"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                m.migrated(CASE, state, public, row)
        state, public, row = fixtures()
        public["apps"].append(row["apps"][0])
        with self.assertRaises(ValueError):
            m.migrated(CASE, state, public, row)
        state, public, row = fixtures()
        state["repos"]["42"]["apps"].append(row["apps"][0])
        with self.assertRaises(ValueError):
            m.migrated(CASE, state, public, row)

    def test_reject_tampered_candidate(self):
        for key, value in (("sha256", "b"*64), ("signerSha256Set", [CASE.old_signers[0]]),
                           ("size", 1), ("download", "https://example.com/file.apk"),
                           ("signatureStatus", "unavailable")):
            state, public, row = fixtures()
            row["apps"][0]["apk"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                m.migrated(CASE, state, public, row)
        for key, value in (("package", CASE.old), ("versionCode", "17"), ("releaseTag", "v2.2.2"),
                           ("publisherMetadataMatched", False)):
            state, public, row = fixtures()
            row["apps"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                m.migrated(CASE, state, public, row)

    def test_reject_partial_or_wrong_variant(self):
        state, public, row = fixtures()
        row["retry"] = True
        with self.assertRaises(ValueError):
            m.migrated(CASE, state, public, row)
        state, public, row = fixtures()
        row["apps"][0]["variants"].pop()
        with self.assertRaises(ValueError):
            m.migrated(CASE, state, public, row)
        state, public, row = fixtures()
        row["apps"][0]["variants"][0]["sha256"] = "c"*64
        with self.assertRaises(ValueError):
            m.migrated(CASE, state, public, row)

    def test_sealed_plan_and_apply_entry_point(self):
        import os
        import subprocess
        import sys
        import tempfile
        from pathlib import Path

        state, public, row = fixtures()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            checkpoint, stage = root / "checkpoint", root / "stage"
            m.bot.save(checkpoint / "state.json", state)
            m.bot.save(checkpoint / "public" / "catalog.json", public)
            m.bot.save(stage / "state.json", row)
            m.bot.save(stage / "plan.json", CASE.plan)
            revision = "a" * 40
            (stage / "base-rev").write_text(revision + "\n")
            env = {**os.environ, "COREFETCH_CHECKPOINT_KEY": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
                   "GITHUB_REPOSITORY": "elhizazi1/CoreFetch-Catalog", "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1"}
            envelope = root / "sealed.bin"
            incoming = root / "incoming"
            sealer = str(m.ROOT / "ops" / "checkpoint_envelope.py")
            subprocess.run([sys.executable, sealer, "seal", str(stage), str(envelope)], env=env, check=True)
            subprocess.run([sys.executable, sealer, "open", str(envelope), str(incoming)], env=env, check=True)
            cmd = [sys.executable, str(m.ROOT / "ops" / "package_migration.py"), "apply", "--case", CASE.case_id,
                   "--checkpoint", str(checkpoint), "--stage", str(incoming), "--base"]
            self.assertNotEqual(subprocess.run([*cmd, "b" * 40], capture_output=True).returncode, 0)
            self.assertEqual(m.bot.obj(checkpoint / "public" / "catalog.json"), public)
            subprocess.run([*cmd, revision], check=True)
            after = m.bot.obj(checkpoint / "public" / "catalog.json")
            self.assertEqual(after["apps"][0]["package"], CASE.new)
            self.assertEqual(after["apps"][1], public["apps"][1])
            self.assertEqual(m.bot.obj(checkpoint / "state.json")["repos"]["42"], state["repos"]["42"])
            self.assertTrue((checkpoint / "public" / "release-watch.json").exists())
            # A repeated apply fails closed rather than touching the new state.
            self.assertNotEqual(subprocess.run([*cmd, revision], capture_output=True).returncode, 0)

    def test_unapproved_case_is_rejected(self):
        with self.assertRaises(ValueError):
            m.approved_case("unreviewed")
