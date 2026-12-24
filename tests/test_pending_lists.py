import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'site'))
import pending_lists as P

PAGE = '<script type="application/json" id="cfPendingData">{"generatedAt":"t","apps":[]}</script>'


class PendingListTests(unittest.TestCase):
    def state(self):
        return {'githubDocs': {'queue': ['a/new', 'A/Done', 'bad slug']},
                'repos': {
                    '1': {'state': 'no_release_apk', 'repo': {'name': 'o/noapk', 'topics': ['Shizuku'], 'githubStars': 5, 'description': ' hi  there '}},
                    '2': {'state': 'no_release_apk', 'repo': {'name': 'o/other', 'topics': ['x']}},
                    '3': {'state': 'no_release_apk', 'repo': {'name': 'o/Published', 'topics': ['shizuku']}},
                    '4': {'state': 'indexed', 'repo': {'name': 'a/done'}}}}

    def test_lists(self):
        lists = P.build(self.state(), [{'repository': 'o/published'}])
        self.assertEqual(lists['queueApps'], [])
        self.assertEqual(lists['noApkApps'], [])
        P.SHOW_QUEUE = True
        try:
            lists = P.build(self.state(), [{'repository': 'o/published'}])
        finally:
            P.SHOW_QUEUE = False
        self.assertEqual([r['repository'] for r in lists['queueApps']], ['a/new'])
        P.SHOW_NO_APK = True
        P.SHOW_QUEUE = True
        try:
            lists = P.build(self.state(), [{'repository': 'o/published'}])
        finally:
            P.SHOW_NO_APK = False
            P.SHOW_QUEUE = False
        self.assertEqual([r['repository'] for r in lists['noApkApps']], ['o/noapk'])
        self.assertEqual(lists['noApkApps'][0]['shortDescription'], 'hi there')

    def test_page_keeps_existing_payload(self):
        out = P.augment(PAGE, {'queueApps': [{'name': '<b>'}], 'noApkApps': []})
        self.assertNotIn('<b>', out)
        self.assertIn('"generatedAt":"t"', out)
        self.assertIn('queueApps', out)

    def test_empty_slot_is_left_alone(self):
        empty = '<script type="application/json" id="cfPendingData"></script>'
        self.assertEqual(P.augment(empty, {'queueApps': []}), empty)


if __name__ == '__main__':
    unittest.main()


class UnconfirmedTests(unittest.TestCase):
    def test_topic_repo_with_unscanned_apk_is_listed(self):
        import pending_lists as P
        row = {'repo': {'name': 'a/b', 'topics': ['Shizuku'], 'githubStars': 5},
               'workMarker': [[1, 'v1', 2, '', '', 3, 'x.apk']],
               'binaryCache': {'2': {'package': 'a.b.app', 'versionName': '1'}}}
        out = P.unconfirmed([row], set(), set())
        self.assertEqual([o['package'] for o in out], ['a.b.app'])
        self.assertEqual(P.unconfirmed([row], {'a.b.app'}, set()), [])
        row['binaryCache']['2']['debuggable'] = True
        self.assertEqual(P.unconfirmed([row], set(), set()), [])


class UnconfirmedDownloadTests(unittest.TestCase):
    def test_unconfirmed_row_has_download_and_never_claims_unchecked_signature(self):
        row = {'repo': {'name': 'a/b', 'topics': ['shizuku']},
               'workMarker': [[1, 'v1', 2, '', '2026-01-01T00:00:00Z', 1000, 'app-v1.apk']],
               'binaryCache': {'2': {'package': 'a.b.app', 'versionName': '1', 'versionCode': 3}}}
        item = P.unconfirmed([row], set(), set())[0]
        self.assertEqual(item['apk']['download'], 'https://github.com/a/b/releases/download/v1/app-v1.apk')
        self.assertNotIn('signatureStatus', item['apk'])
        self.assertTrue(item['unconfirmed'])
        row['binaryCache']['2']['signatureStatus'] = 'invalid'
        self.assertEqual(P.unconfirmed([row], set(), set()), [])


class UnconfirmedIconTargetTests(unittest.TestCase):
    def test_only_iconless_topic_apks_are_targeted(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import bot
        row = {'repo': {'name': 'a/b', 'topics': ['shizuku']},
               'workMarker': [[1, 'v1', 2, '', 'x', 1000, 'app.apk']],
               'binaryCache': {'2': {'package': 'a.b.app', 'sha256': 'c' * 64}}}
        got = list(bot.unconfirmed_icon_targets(row))
        self.assertEqual(got[0]['apk']['download'], 'https://github.com/a/b/releases/download/v1/app.apk')
        row['binaryCache']['2']['debuggable'] = True
        self.assertEqual(list(bot.unconfirmed_icon_targets(row)), [])
        row['binaryCache']['2'].pop('debuggable')
        row['repo']['topics'] = []
        self.assertEqual(list(bot.unconfirmed_icon_targets(row)), [])


class UnconfirmedDisplayTests(unittest.TestCase):
    def test_saved_readme_and_fastlane_fields_are_used_when_current(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import bot
        row = {'repo': {'name': 'a/b', 'topics': ['shizuku'], 'branch': 'main'},
               'workMarker': [[1, 'v1', 2, '', 'x', 1000, 'app.apk']],
               'binaryCache': {'2': {'package': 'a.b.app'}}}
        row['displayRefresh'] = {'a.b.app': {'key': bot.display_key(row, 'v1'), 'fields': {
            'longDescription': 'Long text', 'icon': 'https://raw.githubusercontent.com/a/b/main/icon.png',
            'screenshots': ['https://raw.githubusercontent.com/a/b/main/s1.png', 'javascript:alert(1)']}}}
        item = P.unconfirmed([row], set(), set())[0]
        self.assertEqual(item['longDescription'], 'Long text')
        self.assertEqual(item['screenshots'], ['https://raw.githubusercontent.com/a/b/main/s1.png'])
        row['displayRefresh']['a.b.app']['key'] = 'stale'
        self.assertNotIn('longDescription', P.unconfirmed([row], set(), set())[0])

    def test_unconfirmed_entries_feed_display_refresh(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import bot
        row = {'repo': {'name': 'a/b', 'topics': ['shizuku']},
               'workMarker': [[1, 'v1', 2, '', 'x', 1000, 'app.apk']], 'binaryCache': {'2': {'package': 'a.b.app'}}}
        self.assertEqual(list(bot.unconfirmed_entries(row)), [{'package': 'a.b.app', 'releaseTag': 'v1'}])


class PriceHintTests(unittest.TestCase):
    def test_pending_cards_get_detected_price(self):
        import json
        html='<script type="application/json" id="cfPendingData">'+json.dumps({'generatedAt':'x','apps':[{'package':'a.b','repository':'o/r'}],'betaApps':[]})+'</script>'
        out=P.augment(html,{},{'o/r':'iap'})
        self.assertIn('"detectedPrice":"iap"',out)


class AssetDownloadTests(unittest.TestCase):
    def test_counts_are_attached_to_matching_asset_only(self):
        asset = (1, 'app.apk', 1000, '')
        apk = P._apk('o/r', 'v1', asset, {}, {'v1/app.apk': 7, 'v1/other.apk': 9})
        self.assertEqual(apk['downloadCount'], 7)
        self.assertNotIn('downloadCount', P._apk('o/r', 'v1', asset, {}, {'v2/app.apk': 3}))


class IdentityHintTests(unittest.TestCase):
    def test_related_and_unrelated_packages(self):
        self.assertTrue(P.identity_matches('com.troikoss.pensum', 'troikoss/Pensum'))
        self.assertTrue(P.identity_matches('com.rosan.installer.x.revived', 'wxxsfxyzm/InstallerX-Revived'))
        self.assertTrue(P.identity_matches('in.hridayan.ashell', 'DP-Hridayan/aShellYou'))
        self.assertFalse(P.identity_matches('bin.mt.plus', 'uzvarUA/shaders'))

    def test_apk_carries_a_valid_sha256_only(self):
        sha = 'a' * 64
        apk = P._apk('o/r', 'v1', (1, 'app.apk', 1000, 'x'), {'sha256': sha})
        self.assertEqual(apk['sha256'], sha)
        self.assertNotIn('sha256', P._apk('o/r', 'v1', (1, 'app.apk', 1000, 'x'), {'sha256': 'zz'}))
