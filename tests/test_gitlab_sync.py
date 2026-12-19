import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'site'))
import gitlab_sync as G
import build_public as B
import pending_lists as P

SIGNER = 'a' * 64


def item(**extra):
    base = {'project': 'user/app', 'name': 'App', 'description': 'A Shizuku app', 'stars': 3, 'tag': 'v1.0',
            'asset': 'app.apk', 'url': 'https://gitlab.com/user/app/-/package_files/1/download/app.apk', 'sha256': 'b' * 64,
            'package': 'com.example.app', 'versionName': '1.0', 'versionCode': 10, 'signature': 'verified',
            'signers': [SIGNER], 'role': 'mandatory', 'released': '2026-12-01T10:00:00+00:00'}
    base.update(extra)
    return base


class GitlabSyncTests(unittest.TestCase):
    def test_verified_role_becomes_gitlab_row_and_passes_public_builder(self):
        row = G.catalog_row(item())
        self.assertEqual(row['distribution'], 'gitlab')
        self.assertEqual(row['repository'], '')
        self.assertEqual(row['releaseUrl'], 'https://gitlab.com/user/app/-/releases/v1.0')
        self.assertEqual(B.distribution_url(row['releaseUrl'], row['package'], source='gitlab'), row['releaseUrl'])
        self.assertTrue(B.distribution_url('https://gitlab.com/user/app/-/package_files/1/download/app.apk', row['package'], True, 'gitlab'))

    def test_unconfirmed_or_unsigned_is_not_a_catalog_row(self):
        self.assertIsNone(G.catalog_row(item(role='review')))
        self.assertIsNone(G.catalog_row(item(signature='unverified')))
        state = {'results': {'user/app': item(role='review')}}
        self.assertEqual(G.rows(state, set()), [])
        self.assertEqual([r['package'] for r in G.unconfirmed(state, set())], ['com.example.app'])
        self.assertEqual(G.unconfirmed(state, {'com.example.app'}), [])

    def test_overlap_and_bad_links_are_rejected(self):
        state = {'results': {'user/app': item()}}
        self.assertEqual(G.rows(state, {'com.example.app'}), [])
        self.assertIsNone(G.catalog_row(item(url='https://evil.example/app.apk')))
        self.assertIsNone(B.distribution_url('https://gitlab.com.evil.com/u/a/-/releases/v1', 'com.example.app', source='gitlab'))
        self.assertIsNone(B.distribution_url('https://gitlab.com/u/a/-/releases/v1?x=1', 'com.example.app', source='gitlab'))
        self.assertIsNone(B.distribution_url('https://gitlab.com/u/a/x.zip', 'com.example.app', True, 'gitlab'))

    def test_pending_lists_include_gitlab_unconfirmed(self):
        state = {'repos': {}, 'gitlab': {'results': {'user/app': item(role='review')}}}
        self.assertEqual([r['package'] for r in P.build(state, [])['unconfirmedApps']], ['com.example.app'])

    def test_disabled_by_default(self):
        import os
        os.environ.pop('COREFETCH_GITLAB', None)
        self.assertFalse(G.enabled())


if __name__ == '__main__':
    unittest.main()


class FlagTests(unittest.TestCase):
    def test_true_and_on_both_enable(self):
        import os
        for value, expected in (('on', True), ('true', True), ('TRUE', True), ('off', False), ('', False)):
            os.environ['COREFETCH_GITLAB'] = value
            self.assertEqual(G.enabled(), expected, value)
        os.environ.pop('COREFETCH_GITLAB')


class ExtrasAndDownloadTests(unittest.TestCase):
    def test_unconfirmed_gitlab_card_has_download(self):
        card = G.unconfirmed({'results': {'u/a': item(role='review')}}, set())[0]
        self.assertTrue(card['apk']['download'].startswith('https://gitlab.com/'))
        self.assertTrue(card['unconfirmed'] and card['pendingReview'])
        self.assertIn('signatureStatus', card['apk'])
        card = G.unconfirmed({'results': {'u/a': item(role='review', signature='unverified')}}, set())[0]
        self.assertNotIn('signatureStatus', card['apk'])


class CommunityRoleTests(unittest.TestCase):
    def test_owner_role_overrides_scan_role_but_needs_verified_signature(self):
        row = G.catalog_row(item(role='review', humanRole='optional'))
        self.assertEqual(row['shizukuRole'], 'optional')
        self.assertIsNone(G.catalog_row(item(role='review', humanRole='optional', signature='unverified')))
        self.assertIsNone(G.catalog_row(item(role='review', humanRole=None)))
        self.assertEqual(G.unconfirmed({'results': {'u/a': item(role='review', humanRole='optional')}}, set()), [])
