import copy
import json
import unittest

import bot
from publisher_display import (matching_release_notes, merge_new_release_notes, merge_publisher_details,
                               note_fields, project_publisher_details)
from verify_release_delta import verify
from fast_release import merge_release

NAME = 'dev/app'
PKG = 'com.example.app'
SHA = 'a'*64
STAMP = {'version_name':'2.5.4','version_code':15}
DECLARED = {'package_name': PKG, **STAMP, 'changelog':'English notes',
            'locales': {'ar':{'changelog':'ما الجديد','developer_name':'Publisher'},
                        'fr':{'changelog':'Nouveautés'}}}


class LocalizedChangelogTests(unittest.TestCase):
    def test_exact_version_fields_and_projection(self):
        details = bot.publisher_details(DECLARED,NAME,'main')
        projected = project_publisher_details(details)
        self.assertEqual(projected['ar']['changelog'],'ما الجديد')
        self.assertEqual(projected['ar']['changelog_version_code'],15)
        self.assertEqual(projected['default']['changelog'],'English notes')
        self.assertEqual(projected['ar']['developer_name'],'Publisher')
        self.assertEqual(matching_release_notes(details,{'versionName':'2.5.4','versionCode':15})['fr']['changelog'],'Nouveautés')
        self.assertEqual(matching_release_notes(details,{'versionName':'2.5.5','versionCode':16}),{})
        self.assertFalse(note_fields('Unbound','2.5.4',None))
        self.assertFalse(note_fields('Unbound',None,15))

    def test_wrong_version_default_cannot_replace_pinned_notes(self):
        new={**DECLARED,'version_name':'2.5.5','version_code':16,'changelog':'newer',
             'locales':{'ar':{'changelog':'newer'}}}
        class Fake:
            def raw(self,url):
                return json.dumps(new if '/main/' in url else DECLARED)
        docs,*_=bot.metadata(Fake(),{'name':NAME,'branch':'main','description':'App'},
                            'v2.5.4',PKG,{},'2.5.4',15)
        self.assertEqual(docs['publisherDetails']['ar']['changelog'],'ما الجديد')
        self.assertEqual(docs['changelog'],'English notes')
        docs,*_=bot.metadata(Fake(),{'name':NAME,'branch':'main','description':'App'},
                            'v2.5.6',PKG,{},'2.5.6',17)
        self.assertFalse(docs.get('changelog'))
        self.assertNotIn('changelog',docs['publisherDetails']['ar'])

    def test_unbound_legacy_field_dropped_and_new_notes_atomic(self):
        base={'ar':{'developer_name':'Publisher',**note_fields('Old','2.5.4',15)}}
        self.assertNotIn('changelog',project_publisher_details({'ar':{'changelog':'unbound'}}).get('ar',{}))
        patched=merge_publisher_details(base,{'ar':note_fields('New','2.5.5',16)})
        self.assertEqual(patched['ar']['developer_name'],'Publisher')
        self.assertEqual(patched['ar']['changelog'],'New')
        self.assertEqual(patched['ar']['changelog_version_code'],16)

    def test_fast_release_only_copies_matching_note_fields(self):
        old={'repository':NAME,'package':PKG,'publisherMetadataMatched':True,'versionName':'2.5.4',
             'versionCode':15,'releaseTag':'v2.5.4','publishedAt':'2026-12-27T12:00:00Z',
             'shizukuRole':'mandatory','apk':{'signatureStatus':'verified','signerSha256Set':[SHA]},
             'publisherDetails':{'ar':{'developer_name':'Publisher',**note_fields('Old','2.5.4',15)}}}
        new={**old,'versionName':'2.5.5','versionCode':16,'releaseTag':'v2.5.5','publishedAt':'2026-12-29T12:00:00Z',
             'publisherDetails':{'ar':{'developer_name':'Different',**note_fields('New','2.5.5',16)},
                                 'fr':note_fields('Stale','2.5.4',15)}}
        merged=merge_release(old,new)
        self.assertEqual(merged['publisherDetails']['ar']['developer_name'],'Publisher')
        self.assertEqual(merged['publisherDetails']['ar']['changelog'],'New')
        self.assertNotIn('fr',merged['publisherDetails'])
        self.assertEqual(verify({'apps':[old]},{'apps':[merged]},{NAME}),1)
        tampered=copy.deepcopy(merged)
        tampered['publisherDetails']['ar']['developer_name']='Different'
        with self.assertRaises(ValueError):
            verify({'apps':[old]},{'apps':[tampered]},{NAME})
        wrong=copy.deepcopy(new);wrong['publisherMetadataMatched']=False
        self.assertEqual(merge_new_release_notes({**old,'publisherMetadataMatched':False},wrong),old['publisherDetails'])
