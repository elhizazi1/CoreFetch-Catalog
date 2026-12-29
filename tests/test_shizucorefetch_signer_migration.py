"""Exact reviewed ShizuCoreFetch signer transition; reject all lookalikes."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bot
import apk_signatures as sig
from fast_release import merge_release
from test_catalog import Fake, INFO, BINARY, src
from ops.full_scan_writer import merge_row
from ops.private_catalog_writer import targeted_release_patch
from build_public import build

REPO = "elhizazi1/ShizuCoreFetch"
PKG = "xyz.siwane.shizucorefetch"
OLD_CERT = "a40da80a59d170caa950cf15c18c454d47a39b26989d8b640ecd745ba71bf5dc"
NEW_CERT = "e2c3218f11a99520da349eb1b561befba7485f9033d4157976ce88e8624ea767"
SHA = "f1aaa70bba5d22ece78d98a148ccf6a34f9156a109d35f6134b78b115902746e"
def record(version, code, cert, size, date, **extra):
    tag = "v" + version
    return {
        "repository": REPO, "package": PKG, "name": "ShizuCoreFetch",
        "releaseTag": tag, "version": version, "versionName": version,
        "versionCode": str(code), "publishedAt": date, "shizukuRole": "mandatory",
        "apk": {"name": "app-release-sign.apk", "size": size,
                "download": f"https://github.com/{REPO}/releases/download/{tag}/app-release-sign.apk",
                "signatureStatus": "verified", "signerSha256Set": [cert], **extra},
        "variants": [],
    }

OLD = record("2.5.3", 14, OLD_CERT, 5623948, "2026-12-24T09:50:47Z")
NEW = record("2.5.4", 15, NEW_CERT, 5669006, "2026-12-29T14:54:17Z", sha256=SHA)


class SigningMigrationTests(unittest.TestCase):
    def test_exact_release_passes_each_persistence_gate(self):
        self.assertTrue(sig.approved_signer_transition(OLD, NEW))
        self.assertEqual(merge_release(OLD, NEW)["apk"], NEW["apk"])
        self.assertEqual(merge_row(OLD, NEW)["apk"], NEW["apk"])
        result, count = targeted_release_patch({"apps": [OLD]}, {"apps": [NEW]}, {REPO.casefold()})
        self.assertEqual(count, 1)
        self.assertEqual(result["apps"][0]["releaseTag"], "v2.5.4")

    def test_rejects_every_near_miss(self):
        changes = [
            {**NEW, "package": "xyz.siwane.other"},
            {**NEW, "repository": "other/ShizuCoreFetch"},
            {**NEW, "releaseTag": "v2.5.5"},
            {**NEW, "versionName": "2.5.5"},
            {**NEW, "versionCode": "16"},
            {**NEW, "distribution": "fdroid"},
            {**NEW, "variants": [NEW["apk"]]},
            {**NEW, "apk": {**NEW["apk"], "sha256": "0"*64}},
            {**NEW, "apk": {**NEW["apk"], "signatureStatus": "unavailable"}},
            {**NEW, "apk": {**NEW["apk"], "signerSha256Set": ["b"*64]}},
            {**NEW, "apk": {**NEW["apk"], "signerSha256Set": [NEW_CERT, "b"*64]}},
            {**NEW, "apk": {**NEW["apk"], "size": 5669007}},
            {**NEW, "apk": {**NEW["apk"], "name": "other.apk"}},
            {**NEW, "apk": {**NEW["apk"], "download": "https://example.com/other.apk"}},
        ]
        for item in changes:
            with self.subTest(item=item):
                self.assertFalse(sig.approved_signer_transition(OLD, item))
                with self.assertRaises((ValueError, KeyError)):
                    merge_release(OLD, item)
                self.assertEqual(merge_row(OLD, item), OLD)
        self.assertFalse(sig.approved_signer_transition({**OLD, "releaseTag": "v2.5.2"}, NEW))
        self.assertFalse(sig.approved_signer_transition(NEW, OLD))

    def test_public_projection_pins_digest_only_to_reviewed_binary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src_path = root/"catalog.json"
            src_path.write_text(json.dumps({"apps": [NEW]}))
            build(src_path, root/"public")
            public = json.loads((root/"public"/"catalog.json").read_text())["apps"][0]
            self.assertEqual(public["apk"]["sha256"], SHA)
            self.assertTrue(sig.approved_signer_transition(OLD, public))
            tampered = {**NEW, "apk": {**NEW["apk"], "sha256": "0"*64}}
            src_path.write_text(json.dumps({"apps": [tampered]}))
            build(src_path, root/"tampered-public")
            item = json.loads((root/"tampered-public"/"catalog.json").read_text())["apps"][0]
            self.assertNotIn("sha256", item["apk"])
            self.assertFalse(sig.approved_signer_transition(OLD, item))

    def test_scan_reconsiders_previously_withheld_same_release(self):
        release = {
            "id": 1, "tag_name": "v2.5.4", "published_at": NEW["publishedAt"],
            "html_url": f"https://github.com/{REPO}/releases/tag/v2.5.4",
            "body": "Release notes",
            "assets": [{
                "id": 965686634, "name": "app-release-sign.apk", "size": 5669006,
                "state": "uploaded", "browser_download_url": NEW["apk"]["download"],
                "digest": "sha256:" + SHA, "updated_at": "2026-12-29T14:54:17Z",
            }],
        }
        class Publisher(Fake):
            def download(self, url, path, limit):
                super().download(url, path, limit)
                return SHA
            def raw(self, url):
                if url.endswith("shizu_store.json"):
                    return json.dumps({"package_name": PKG,"app_name": "ShizuCoreFetch"})
                return ""
        repo = {**INFO, "name": REPO, "pushed": "2026-12-29T14:54:17Z"}
        marker = [bot.fingerprint(release, release["assets"][0])]
        row = {"repo": repo, "apps": [copy.deepcopy(OLD)], "etag": 'W/"1"',
               "marker": marker, "context": [repo["pushed"], repo["license"], None],
               "sourceRef": "v2.5.4", "sourcePushed": repo["pushed"], "sourceSha": "b"*40,
               "source": src(), "workMarker": marker}
        binary = {**BINARY, "package": PKG, "versionCode": "15", "versionName": "2.5.4"}
        with patch.object(bot, "inspect", return_value=binary), patch.object(bot, "role", return_value=("mandatory", {})), patch.object(bot, "verify_signers", return_value={"status": "verified", "signerSha256Set": [NEW_CERT]}):
            status=bot.check_repo(Publisher([release]), row, 6, 1770000000, refresh_source=False, refresh_dex=False)
        self.assertEqual(status, "indexed")
        self.assertEqual(row["apps"][0]["releaseTag"], "v2.5.4")
        self.assertTrue(sig.approved_signer_transition(OLD, row["apps"][0]))
        self.assertFalse(row["reviews"])
