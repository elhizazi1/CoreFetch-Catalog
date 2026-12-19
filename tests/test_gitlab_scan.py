import re
import unittest

import gitlab_scan as g


class GitlabScanTests(unittest.TestCase):
    def test_only_plain_gitlab_https_links_are_trusted(self):
        self.assertTrue(g.trusted_url('https://gitlab.com/a/b/-/releases/v1/downloads/app.apk'))
        for bad in ('http://gitlab.com/a.apk', 'https://evil.com/a.apk', 'https://gitlab.com.evil.com/a.apk',
                    'https://user:pw@gitlab.com/a.apk', 'https://gitlab.com:8443/a.apk', 'https://gitlab.com/a b.apk',
                    '', None, 'https://gitlab.com\\evil'):
            self.assertFalse(g.trusted_url(bad), bad)

    def test_spam_projects_are_dropped(self):
        self.assertTrue(g.is_spam('rachel.green.r/ecoscan-41295637-deletion_scheduled-90181081'))
        self.assertFalse(g.is_spam('sunilpaulmathew/ashell'))

    def test_apk_links_pick_stable_release_apks(self):
        debug = re.compile(r'debug', re.I)
        release = {'tag_name': 'v1.2', 'assets': {'links': [
            {'name': 'app-debug.apk', 'direct_asset_url': 'https://gitlab.com/x/y/-/releases/v1.2/downloads/app-debug.apk'},
            {'name': 'app-universal.apk', 'direct_asset_url': 'https://gitlab.com/x/y/-/releases/v1.2/downloads/app-universal.apk'},
            {'name': 'notes.txt', 'url': 'https://gitlab.com/x/y/notes.txt'},
            {'name': 'evil.apk', 'url': 'https://example.com/evil.apk'}]}}
        links = g.apk_links(release, debug)
        self.assertEqual([x['name'] for x in links], ['app-universal.apk'])
        self.assertEqual(g.apk_links(dict(release, tag_name='v2-beta1'), debug), [])
        self.assertEqual(g.apk_links(dict(release, upcoming_release=True), debug), [])
        self.assertEqual(g.apk_links(None), [])

    def test_report_counts(self):
        rows = [{'project': 'a/b', 'tag': 'v1', 'package': 'p.a', 'role': 'optional', 'signature': 'verified'},
                {'project': 'c/d', 'tag': 'v2', 'package': 'p.c', 'role': 'review', 'signature': 'verified'},
                {'project': 'e/f', 'tag': 'v3', 'error': 'ValueError: x'}]
        text = g.report(rows, ['g/h'])
        self.assertIn('Would be listed (Shizuku role found in the APK): **1**', text)
        self.assertIn('Failed: **1**', text)


if __name__ == '__main__':
    unittest.main()
