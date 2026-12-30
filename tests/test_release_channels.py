import unittest
from unittest.mock import patch
import bot
from experimental_releases import release_assets
from release_channels import catalog_releases
from test_catalog import INFO, BINARY, Fake, src

REPO = 'elhizazi1/ShizuCoreFetch'


def release(repo, tag, filename, prerelease):
    return {'id': 1, 'tag_name': tag, 'prerelease': prerelease,
            'draft': False, 'body': 'Release notes',
            'html_url': f'https://github.com/{repo}/releases/tag/{tag}',
            'assets': [{'id': 2, 'name': filename, 'size': 100, 'state': 'uploaded',
                        'browser_download_url': f'https://github.com/{repo}/releases/download/{tag}/{filename}',
                        'digest': 'sha256:' + 'a' * 64}]}


class ReleaseChannelTests(unittest.TestCase):
    def test_foss_preview_does_not_replace_standard_beta(self):
        stable = release(REPO, 'v2.5.4', 'app-release-sign.apk', False)
        beta = release(REPO, 'v2.5.5-beta.5', 'app-release-sign.apk', True)
        foss = release(REPO, 'foss-v2.5.5-preview.1', 'app-foss.apk', True)
        for rows in ([foss, beta, stable], [beta, foss, stable]):
            self.assertEqual(catalog_releases(REPO, rows), [beta, stable])
            self.assertIs(release_assets(rows, REPO)[0], beta)
        self.assertEqual(release_assets([foss, stable], REPO), (None, None))

    def test_stable_lane_also_ignores_auxiliary_tags(self):
        stable = release(REPO, 'v2.5.4', 'app-release-sign.apk', False)
        foss = release(REPO, 'foss-v2.5.5', 'app-foss.apk', False)
        row = {'repo': dict(INFO, name=REPO)}
        api = Fake([foss, stable])
        with patch.object(bot, 'inspect', side_effect=lambda kind, path: src() if kind == 'source' else dict(BINARY)):
            status = bot.check_repo(api, row, 6, 1770000000)
        self.assertEqual(status, 'indexed')
        self.assertEqual(row['apps'][0]['releaseTag'], stable['tag_name'])
        self.assertTrue(all('app-foss.apk' not in url for url in api.downloads))

    def test_unconfigured_repositories_unchanged(self):
        repo = 'other/developer'
        foss = release(repo, 'foss-v2.5.5-preview.1', 'app-foss.apk', True)
        self.assertEqual(catalog_releases(repo, [foss]), [foss])
        self.assertIs(release_assets([foss], repo)[0], foss)
        self.assertEqual(catalog_releases(REPO.upper(), [foss]), [])


if __name__ == '__main__':
    unittest.main()
