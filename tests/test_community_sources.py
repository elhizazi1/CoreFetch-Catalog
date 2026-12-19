import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'site'))
import community_seed as C
import fdroid_sync as F
import distribution_metadata as D

SIGNER = 'a' * 64
CAND = {'com.x.app': {'package': 'com.x.app', 'name': 'X', 'signer': SIGNER, 'versionCode': 10, 'sha256': 'b' * 64}}


class ParseTests(unittest.TestCase):
    def test_every_supported_link(self):
        cases = {
            'https://github.com/a/b': ('github', 'a/b'),
            'https://gitlab.com/g/sub/p/': ('gitlab', 'g/sub/p'),
            'https://f-droid.org/packages/com.x.app/': ('fdroid', 'com.x.app'),
            'https://f-droid.org/en/packages/com.x.app': ('fdroid', 'com.x.app'),
            'https://apt.izzysoft.de/fdroid/index/apk/com.x.app': ('izzy', 'com.x.app'),
            'https://play.google.com/store/apps/details?id=com.x.app&hl=ar': ('play', 'com.x.app'),
        }
        for url, expected in cases.items():
            self.assertEqual(C.parse_source(url), expected, url)
        for bad in ('https://evil.example/a/b', 'http://github.com/a/b', 'https://gitlab.com/../x',
                    'https://f-droid.org.evil.com/packages/com.x.app', 'https://play.google.com/store/apps/details?id='):
            self.assertIsNone(C.parse_source(bad), bad)

    def test_only_the_owner_approves_and_role_is_read(self):
        owner = {'user': {'id': 1}, 'body': '/approve https://gitlab.com/g/p mandatory'}
        other = {'user': {'id': 2}, 'body': owner['body']}
        self.assertEqual(C.approved_source(owner, 1), ('gitlab', 'g/p'))
        self.assertIsNone(C.approved_source(other, 1))
        self.assertEqual(C.declared_role(owner, 1), 'mandatory')
        self.assertIsNone(C.approved_repo(owner, 1))


class SeedTests(unittest.TestCase):
    def entry(self, **extra):
        return {'kind': 'fdroid', 'ref': 'com.x.app', 'role': 'optional', 'issue': 7, **extra}

    def test_seed_pins_first_seen_signer_and_never_trusts_a_hash(self):
        seeds, kept = F.community_seeds(CAND, {}, {}, [self.entry()], 'fdroid')
        seed = seeds['com.x.app']
        self.assertEqual(seed['signer_sha256'], SIGNER)
        self.assertEqual(seed['sha256'], '0' * 64)
        self.assertEqual(seed['versionCode'], '9')
        changed = {'com.x.app': dict(CAND['com.x.app'], signer='c' * 64)}
        seeds, _ = F.community_seeds(changed, {}, {'communitySeeds': kept}, [self.entry()], 'fdroid')
        self.assertEqual(seeds['com.x.app']['signer_sha256'], SIGNER)

    def test_without_role_wrong_source_or_curated_it_is_ignored(self):
        self.assertEqual(F.community_seeds(CAND, {}, {}, [self.entry(role=None)], 'fdroid')[0], {})
        self.assertEqual(F.community_seeds(CAND, {}, {}, [self.entry()], 'izzy')[0], {})
        self.assertEqual(F.community_seeds(CAND, {'com.x.app': {}}, {}, [self.entry()], 'fdroid')[0], {})
        self.assertEqual(F.community_seeds({}, {}, {}, [self.entry()], 'fdroid')[0], {})

    def test_seed_is_accepted_only_after_the_apk_check(self):
        from unittest.mock import patch
        import fdroid_feed as feed
        cand = {'com.x.app': {'package': 'com.x.app', 'name': 'X', 'signer': SIGNER, 'versionCode': 10, 'version': '1.0',
                              'sha256': 'b' * 64, 'source': '', 'apkPath': '/com.x.app_10.apk', 'size': 1}}
        seeds, _ = F.community_seeds(cand, {}, {}, [self.entry()], 'fdroid')
        with patch.object(feed, 'static_check') as check:
            accepted, queue, downloads, cache = feed.review(cand, seeds, [], {}, tools=object(), download=lambda u, n: b'x')
        self.assertEqual([c['package'] for c, _ in accepted], ['com.x.app'])
        self.assertEqual(downloads, 1)
        check.assert_called_once()
        accepted, queue, *_ = feed.review(cand, seeds, [], {}, tools=None, download=lambda u, n: b'x')
        self.assertEqual(accepted, [])
        self.assertEqual(queue[0]['status'], 'changed_awaiting_apk_check')


if __name__ == '__main__':
    unittest.main()


class PlayTests(unittest.TestCase):
    def test_play_rows_need_a_valid_package_and_role(self):
        rows = D.community_play_rows([
            {'package': 'com.x.app', 'name': 'My  App', 'role': 'optional'},
            {'package': 'com.x.app2', 'name': 'No role'},
            {'package': 'bad package', 'role': 'mandatory'}])
        self.assertEqual([r['package'] for r in rows], ['com.x.app'])
        self.assertEqual(rows[0]['name'], 'My App')
        public = []
        D.add_google_play(public, (), [{'package': 'com.x.app', 'name': 'A', 'role': 'secondary'}])
        mine = [r for r in public if r['package'] == 'com.x.app'][0]
        self.assertEqual(mine['googlePlay']['url'], 'https://play.google.com/store/apps/details?id=com.x.app')
        self.assertEqual(mine['apk'], {})
        public = [{'package': 'com.x.app'}]
        D.add_google_play(public, (), [{'package': 'com.x.app', 'name': 'A', 'role': 'secondary'}])
        self.assertEqual([r['package'] for r in public].count('com.x.app'), 1)


class PullTests(unittest.TestCase):
    def test_non_github_approvals_are_stored_not_registered(self):
        owner = {'id': 1}
        issue = {'number': 9, 'title': '[App] Cool App', 'updated_at': 't1', 'labels': [{'name': 'catalog-approved'}]}
        comments = [{'id': 5, 'user': owner, 'body': '/approve https://f-droid.org/packages/com.x.app/ optional'}]

        class Api:
            def get(self, path):
                if path.endswith('/repos/' + C.QUEUE):
                    return {'private': False, 'full_name': C.QUEUE, 'owner': owner}, None
                if '/comments' in path:
                    return comments, None
                if '/issues?' in path:
                    return [issue], None
                return None, None
        registered = []
        state = {}
        total = C.pull(Api(), state, lambda *a: registered.append(a))
        self.assertEqual(registered, [])
        self.assertEqual(state['communitySources']['fdroid:com.x.app'],
                         {'kind': 'fdroid', 'ref': 'com.x.app', 'role': 'optional', 'issue': 9, 'name': 'Cool App'})
        self.assertEqual(total, 1)


class PriceTests(unittest.TestCase):
    def test_declared_price_accepts_only_known_classes(self):
        import bot
        self.assertEqual(bot.declared_price('Free'), 'free')
        self.assertEqual(bot.declared_price(' IAP '), 'iap')
        self.assertEqual(bot.declared_price('in app purchases'), 'iap')
        self.assertEqual(bot.declared_price('paid'), 'paid')
        for bad in ('cheap', '', None, 5, '$3'):
            self.assertIsNone(bot.declared_price(bad))

    def test_price_travels_only_through_publisher_details(self):
        import bot
        details = bot.publisher_details({'price': 'iap', 'app_website': 'https://example.com'}, 'a/b', 'main')
        self.assertEqual(details['default']['price'], 'iap')
        self.assertNotIn('price', bot.publisher_details({'price': 'huge'}, 'a/b', 'main').get('default', {}))
