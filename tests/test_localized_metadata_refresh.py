import copy
import json
import unittest
from unittest.mock import patch

from metadata_refresh import refresh_metadata
from ops.private_catalog_writer import targeted_metadata_patch
from publisher_display import project_publisher_details
from test_metadata_refresh import APP, STATE, Api, NAME, SHA

PACKAGE = APP['package']
OLD = {'ar': {'detailed_description': 'قديم 2.5.1', 'banner_url': 'https://example.org/old.png'},
       'fr': {'detailed_description': 'Français conservé'}}
NEW = {'ar': {'detailed_description': 'وصف جديد', 'banner_url': 'https://example.org/old.png'},
       'fr': {'detailed_description': 'Français conservé'}}


class LocalizedApi(Api):
    def __init__(self, package=PACKAGE):
        super().__init__()
        self.package = package

    def raw(self, path):
        assert '/'+SHA+'/' in path
        if not path.endswith('/shizu_store.json'):
            return ''
        return json.dumps({'package_name': self.package,
                           'locales': {'ar': {'detailed_description': 'وصف جديد', 'banner_url': 'http://invalid.example/image.png'},
                                       'fr': {'detailed_description': ''}}}, ensure_ascii=False)


def state_with(details=OLD, verified=True):
    state = copy.deepcopy(STATE)
    row = state['repos']['8']['apps'][0]
    row['publisherMetadataMatched'] = verified
    row['publisherDetails'] = copy.deepcopy(details)
    return state


def public_rows(state):
    a = state['repos']['8']['apps'][0]
    x = {k: v for k, v in a.items() if k != 'sources'}
    if a.get('publisherMetadataMatched'):
        x['publisherDetails'] = project_publisher_details(a.get('publisherDetails'))
    return {'apps': [x, {'repository': 'other/project', 'package': 'other.package', 'apk': {'download': 'untouched'}}]}


def run_scan(state, api=None):
    with patch('metadata_refresh.inspect', return_value={}), patch('metadata_refresh.fastlane_archive_text', return_value={}):
        return refresh_metadata(api or LocalizedApi(), state, NAME, SHA)


class LocalizedMetadata(unittest.TestCase):
    def test_updates_localized_description_without_erasing_other_data(self):
        old = state_with()
        staged = copy.deepcopy(old)
        self.assertEqual(run_scan(staged), 'metadata_checked')
        app = staged['repos']['8']['apps'][0]
        self.assertEqual(app['publisherDetails'], NEW)
        self.assertEqual(app['apk'], APP['apk'])
        before, after = public_rows(old), public_rows(staged)
        merged, internal, count, checked = targeted_metadata_patch(before, after, old, staged, {NAME: SHA})
        self.assertEqual(count, 1)
        self.assertEqual(merged['apps'][0]['publisherDetails'], before['apps'][0]['publisherDetails'] | NEW)
        self.assertEqual(merged['apps'][0]['apk'], before['apps'][0]['apk'])
        self.assertEqual(merged['apps'][1], before['apps'][1])
        self.assertNotIn('metadataPublisherProof', internal)
        self.assertEqual(checked, {NAME: SHA})

    def test_can_repair_public_metadata_even_if_private_is_current(self):
        old = state_with(NEW)
        staged = copy.deepcopy(old)
        run_scan(staged)
        before = public_rows(state_with(OLD))
        merged, internal, count, _ = targeted_metadata_patch(before, public_rows(staged), old, staged, {NAME: SHA})
        self.assertEqual(count, 1)
        self.assertEqual(merged['apps'][0]['publisherDetails'], NEW)

    def test_wrong_package_and_unverified_do_not_update_localized_details(self):
        for state, api in ((state_with(), LocalizedApi('wrong.package')),
                           (state_with(verified=False), LocalizedApi())):
            run_scan(state, api)
            self.assertEqual(state['repos']['8']['apps'][0]['publisherDetails'], OLD)
            self.assertEqual(state['metadataPublisherProof'][NAME]['packages'], {})

    def test_reject_unobserved_field_and_tampered_projection(self):
        old = state_with()
        staged = copy.deepcopy(old)
        run_scan(staged)
        wrong = copy.deepcopy(staged)
        wrong['repos']['8']['apps'][0]['publisherDetails']['fr']['detailed_description'] = 'not observed'
        with self.assertRaises(ValueError):
            targeted_metadata_patch(public_rows(old), public_rows(wrong), old, wrong, {NAME: SHA})
        wrong_public = public_rows(staged)
        wrong_public['apps'][0]['publisherDetails']['ar']['detailed_description'] = 'tampered'
        with self.assertRaises(ValueError):
            targeted_metadata_patch(public_rows(old), wrong_public, old, staged, {NAME: SHA})
        wrong = copy.deepcopy(staged)
        wrong['metadataPublisherProof'][NAME]['sha'] = 'b' * 40
        with self.assertRaises(ValueError):
            targeted_metadata_patch(public_rows(old), public_rows(wrong), old, wrong, {NAME: SHA})

    def test_reject_missing_proof_and_update_to_apk(self):
        old = state_with()
        staged = copy.deepcopy(old)
        run_scan(staged)
        wrong = copy.deepcopy(staged)
        wrong.pop('metadataPublisherProof')
        with self.assertRaises(ValueError):
            targeted_metadata_patch(public_rows(old), public_rows(wrong), old, wrong, {NAME: SHA})
        wrong = copy.deepcopy(staged)
        wrong['repos']['8']['apps'][0]['apk'] = {'download': 'https://example.org/tampered.apk'}
        with self.assertRaises(ValueError):
            targeted_metadata_patch(public_rows(old), public_rows(wrong), old, wrong, {NAME: SHA})

    def test_recover_historical_publisher_match_lost_in_private_release_scan(self):
        old = state_with()
        private_row = old['repos']['8']
        private_row['apps'][0].pop('publisherMetadataMatched')
        # The historical source snapshot may be older than newer release data.
        private_row['publisherMetadata'] = {'key': [NAME, 'main', 'older'],
                                            'packages': [PACKAGE]}
        staged = copy.deepcopy(old)
        self.assertEqual(run_scan(staged), 'metadata_checked')
        self.assertTrue(staged['repos']['8']['apps'][0]['publisherMetadataMatched'])
        before = public_rows(state_with())
        merged, internal, count, _ = targeted_metadata_patch(before, public_rows(staged), old, staged, {NAME: SHA})
        self.assertEqual(count, 1)
        self.assertEqual(merged['apps'][0]['publisherDetails'], NEW)
        self.assertTrue(internal['repos']['8']['apps'][0]['publisherMetadataMatched'])
        self.assertEqual(merged['apps'][0]['apk'], before['apps'][0]['apk'])
        self.assertEqual(merged['apps'][1], before['apps'][1])

    def test_historical_match_requires_correct_repository_and_fresh_metadata(self):
        old = state_with(verified=False)
        old['repos']['8']['publisherMetadata'] = {'key': ['other/repo', 'main', 'older'],
                                                 'packages': [PACKAGE]}
        run_scan(old)
        self.assertFalse(old['repos']['8']['apps'][0]['publisherMetadataMatched'])
        old = state_with(verified=False)
        old['repos']['8']['publisherMetadata'] = {'key': [NAME, 'main', 'older'],
                                                 'packages': [PACKAGE]}
        run_scan(old, LocalizedApi('wrong.package'))
        self.assertFalse(old['repos']['8']['apps'][0]['publisherMetadataMatched'])
