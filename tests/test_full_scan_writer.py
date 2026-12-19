import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ops'))
from full_scan_writer import main, merge_catalog, preserve_state


def app(package, version=1, signer='a'):
    return {'package': package, 'repository': 'o/' + package, 'versionCode': version,
            'apk': {'signerSha256Set': [signer]}}


class FullScanWriterTests(unittest.TestCase):
    def test_missing_apps_are_kept_and_new_ones_added(self):
        merged, added, updated = merge_catalog(
            {'apps': [app('one'), app('two')]}, {'apps': [app('two', 2), app('three')]})
        self.assertEqual([a['package'] for a in merged['apps']], ['one', 'two', 'three'])
        self.assertEqual((added, updated), (1, 1))

    def test_downgrade_or_signer_change_keeps_published_row(self):
        for new in (app('one', 1), app('one', 3, 'other')):
            merged, _, updated = merge_catalog({'apps': [app('one', 2)]}, {'apps': [new]})
            self.assertEqual(merged['apps'], [app('one', 2)])
            self.assertEqual(updated, 0)

    def test_collapsed_scan_is_refused(self):
        with self.assertRaises(ValueError):
            merge_catalog({'apps': [app('a'), app('b'), app('c'), app('d')]}, {'apps': [app('a')]})

    def test_lost_repository_is_restored(self):
        old = {'repos': {'1': {'apps': [app('one')]}}}
        state, restored = preserve_state(old, {'repos': {}})
        self.assertEqual((state['repos'], restored), (old['repos'], 1))

    def test_preview_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = 'a' * 40
            files = {'private/public/catalog.json': {'apps': [app('one')]},
                     'private/state.json': {'repos': {}},
                     'incoming/state.json': {'repos': {}},
                     'incoming/plan.json': {'kind': 'full', 'repos': []},
                     'site/catalog.json': {'apps': [app('one', 2)]}}
            for name, value in files.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(json.dumps(value))
            (root / 'incoming/base-rev').write_text(base)
            before = (root / 'private/public/catalog.json').read_bytes()
            main(['--private', str(root / 'private'), '--incoming', str(root / 'incoming'),
                  '--site', str(root / 'site'), '--base', base, '--publish', 'false'])
            self.assertEqual((root / 'private/public/catalog.json').read_bytes(), before)

class ProviderMergeTests(unittest.TestCase):
    def test_provider_keeps_published_fields_missing_from_scan(self):
        before = {'apps': [], 'providers': [{'package': 'p', 'repository': 'o/r', 'storeCopy': 'x', 'license': 'MIT', 'version': '1'}]}
        candidate = {'apps': [], 'providers': [{'package': 'p', 'repository': 'o/r', 'version': '2'}]}
        merged, _, _ = merge_catalog(before, candidate)
        row = merged['providers'][0]
        self.assertEqual((row['storeCopy'], row['license'], row['version']), ('x', 'MIT', '2'))

