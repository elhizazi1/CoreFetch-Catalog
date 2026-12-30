import copy
import hashlib
import json
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

import bot
from fast_release import refresh
from ops.private_catalog_writer import targeted_release_patch, verified_state, stable_preview_retirement
from verify_release_delta import verify
from release_channels import stable_channel
from stable_auxiliary import approved_auxiliary, supersedes_preview

REPO='elhizazi1/ShizuCoreFetch'
STD='xyz.siwane.shizucorefetch'
FOSS=STD+'.fdroid'
CERT=stable_channel(REPO,FOSS)['signerSha256']

def row(package,tag,code,name,asset,repo=REPO):
    return dict(package=package,repository=repo,name=name,releaseTag=tag,versionCode=code,
                versionName=tag[1:] if package!=FOSS else tag[1:]+'-foss',
                version=tag[1:],publishedAt=f'2026-12-{code:02}T00:00:00Z',
                releaseUrl=f'https://github.com/{repo}/releases/tag/{tag}',shizukuRole='mandatory',
                sourceType='open_source',variants=[],apk=dict(name=asset,size=100,
                    download=f'https://github.com/{repo}/releases/download/{tag}/{asset}',
                    sha256='a'*64,signatureStatus='verified',signerSha256Set=[CERT]))

OLD=row(STD,'v2.5.4',15,'ShizuCoreFetch','app-release-sign.apk')
NEW=row(STD,'v2.5.5',16,'ShizuCoreFetch','app-release-sign.apk')
AUX=row(FOSS,'v2.5.5',16,'ShizuCoreFetch FOSS','app-foss.apk')
OTHER=row('org.other.test','v1.0',1,'Other','other.apk',repo='some/other')
def state():
    return {'repos':{'42':{'repo':{'name':REPO},'apps':[copy.deepcopy(OLD)]},
                     '99':{'repo':{'name':'some/other'},'apps':[copy.deepcopy(OTHER)]}}}
def scanner(aux=AUX):
    def scan(api,work,cap,stamp,**kwargs):
        work['apps']=[copy.deepcopy(NEW),copy.deepcopy(aux)]
        return 'indexed'
    return scan

class StableAuxiliary(unittest.TestCase):
    def test_three_release_assets_exclude_beta_from_stable_scan(self):
        assets=[]
        for name in ('app-beta.apk','app-foss.apk','app-release-sign.apk'):
            assets.append(dict(name=name,size=100,state='uploaded',
                browser_download_url=f'https://github.com/{REPO}/releases/download/v2.5.5/{name}'))
        self.assertEqual([v['name'] for v in bot.apk_assets(dict(tag_name='v2.5.5',assets=assets))],
                         ['app-release-sign.apk','app-foss.apk'])

    def test_publish_two_stable_packages_without_touching_other_catalog_data(self):
        prior=state()
        work=copy.deepcopy(prior)
        self.assertEqual(refresh(None,work,REPO,1,scan=scanner()),'updated')
        before={'apps':[copy.deepcopy(OLD),copy.deepcopy(OTHER)],'providers':[{'name':'preserve'}],'generatedAt':'before'}
        candidate={'apps':[NEW,AUX,dict(OTHER,name='unrelated alteration')],'generatedAt':'after'}
        result,n=targeted_release_patch(before,candidate,{REPO.casefold()})
        self.assertEqual(n,2)
        self.assertEqual(result['apps'][1],OTHER)
        self.assertEqual(result['providers'],before['providers'])
        self.assertEqual(verify(before,result,{REPO.casefold()}),2)
        updated=verified_state(prior,work,{REPO.casefold()},result,before,'release')
        self.assertEqual({r['package'] for r in updated['repos']['42']['apps']},{STD,FOSS})
        self.assertEqual(updated['repos']['99'],prior['repos']['99'])
        self.assertEqual(prior,state())

    def test_real_public_projection_and_same_tag_recovery(self):
        from build_public import build
        from fast_release import refresh
        raw_primary=copy.deepcopy(NEW)
        raw_aux=copy.deepcopy(AUX)
        raw_primary['apk'].update(id=123, downloadCount=20)
        raw_aux['apk'].update(id=124, downloadCount=5)
        previous=state()
        previous['repos']['42']['apps']=[copy.deepcopy(raw_primary)]
        fresh=copy.deepcopy(raw_primary)
        fresh['apk']['downloadCount']=21
        def scan(api,work,cap,stamp,**kwargs):
            work['apps']=[fresh,raw_aux]
            return 'indexed'
        work=copy.deepcopy(previous)
        self.assertEqual(refresh(None,work,REPO,1,scan=scan),'updated')
        self.assertEqual(work['repos']['42']['apps'][0],raw_primary)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            def project(rows,name):
                f=root/(name+'.json')
                f.write_text(json.dumps({'apps':rows,'generatedAt':name}))
                build(f,root/name)
                return json.loads((root/name/'catalog.json').read_text())
            before=project([raw_primary,OTHER],'before')
            candidate=project([raw_primary,raw_aux,OTHER],'after')
            merged,n=targeted_release_patch(before,candidate,{REPO.casefold()})
            self.assertEqual(n,1)
            self.assertEqual(len(merged['apps']),len(before['apps'])+1)
            projected=next(a for a in merged['apps'] if a['package']==FOSS)
            self.assertEqual(projected['apk']['sha256'],raw_aux['apk']['sha256'])
            self.assertNotIn('id',projected['apk'])
            self.assertNotIn('sha256',next(a for a in merged['apps'] if a['package']==STD)['apk'])
            committed=verified_state(previous,work,{REPO.casefold()},merged,before,'release')
            self.assertEqual(committed['repos']['42']['apps'],[raw_primary,raw_aux])
            # Neither a different binary at the same tag nor a forged public
            # digest may pass while adding the auxiliary edition.
            changed=copy.deepcopy(raw_primary)
            changed['apk']['sha256']='b'*64
            def tampered(api,row,cap,stamp,**kwargs):
                row['apps']=[changed,raw_aux]
                return 'indexed'
            held=copy.deepcopy(previous)
            self.assertEqual(refresh(None,held,REPO,1,scan=tampered),'deferred_update_guard')
            self.assertEqual(held,previous)
            forged=copy.deepcopy(merged)
            next(a for a in forged['apps'] if a['package']==FOSS)['apk']['sha256']='b'*64
            with self.assertRaises(ValueError):
                verified_state(previous,work,{REPO.casefold()},forged,before,'release')

    def test_bad_addition_fails_closed(self):
        for extra in (dict(AUX,package='xyz.siwane.unapproved'),
                      dict(AUX,apk={**AUX['apk'],'signerSha256Set':['b'*64]}),
                      dict(AUX,apk={**AUX['apk'],'name':'app-beta.apk'}),
                      dict(AUX,versionName='2.5.5-beta.5'),
                      dict(AUX,releaseTag='v2.5.6'),
                      dict(AUX,repository='someone/fork'),
                      dict(AUX,apk={**AUX['apk'],'sha256':''})):
            with self.subTest(extra=extra):
                before=state()
                old=copy.deepcopy(before)
                self.assertEqual(refresh(None,before,REPO,1,scan=scanner(extra)),'deferred_update_guard')
                self.assertEqual(before,old)
                self.assertFalse(approved_auxiliary(extra,REPO,[NEW]))
                with self.assertRaises(ValueError):
                    verify({'apps':[OLD]},{'apps':[NEW,extra]},{REPO.casefold()})

    def test_foss_metadata_never_reads_standard_fastlane(self):
        paths=['fastlane/metadata/android/en-US/title.txt','fastlane/metadata/android/en-US/full_description.txt',
               'fastlane/metadata/android/en-US/short_description.txt','fastlane/metadata/android/en-US/images/phoneScreenshots/1.png',
               'src/foss/fastlane/metadata/android/en-US/title.txt',
               'src/foss/fastlane/metadata/android/en-US/full_description.txt',
               'src/foss/fastlane/metadata/android/en-US/short_description.txt',
               'src/foss/fastlane/metadata/android/en-US/images/icon.png']
        class API:
            def raw(self,url):
                if url.endswith('shizu_store.json'):
                    return json.dumps({'package_name':STD,'app_name':'ShizuCoreFetch','short_description':'Standard metadata','has_ads':True})
                if url.endswith('src/foss/fastlane/metadata/android/en-US/title.txt'):
                    return 'ShizuCoreFetch FOSS'
                if url.endswith('fastlane/metadata/android/en-US/title.txt'):
                    return 'Standard title'
                return ''
        descriptions={paths[0]:'Standard title',paths[1]:'Standard long',paths[2]:'Standard short',
                      paths[4]:'ShizuCoreFetch FOSS',paths[5]:'FOSS long',paths[6]:'FOSS short'}
        src={'modules':{'app':{'ids':[STD,FOSS]}},'metadata_paths':paths,'fastlane_text':descriptions}
        repo={'name':REPO,'branch':'main','description':'standard repo'}
        docs,*_=bot.metadata(API(),repo,'v2.5.5',FOSS,src,'2.5.5-foss',16)
        self.assertEqual(docs['name'],'ShizuCoreFetch FOSS')
        self.assertEqual(docs['shortDescription'],'FOSS short')
        self.assertEqual(docs['longDescription'],'FOSS long')
        self.assertIn('src/foss/fastlane/',docs['icon'])
        self.assertFalse(docs.get('screenshots'))


    def test_only_auxiliary_preview_is_retired_after_stable_promotion(self):
        old_foss={**row(FOSS,'foss-v2.5.5-preview.1',16,'FOSS preview','app-foss.apk'),
                  'betaRelease':True}
        old_beta={**row(STD,'v2.5.5-beta.5',16,'Standard beta','app-release-sign.apk'),
                  'betaRelease':True}
        other={**OTHER,'betaRelease':True}
        self.assertTrue(supersedes_preview(AUX,old_foss))
        self.assertFalse(supersedes_preview(NEW,old_beta))
        self.assertFalse(supersedes_preview(AUX,{**old_foss,'versionCode':17}))
        self.assertFalse(supersedes_preview(AUX,{**old_foss,'apk':{**old_foss['apk'],'signerSha256Set':['b'*64]}}))
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/'public').mkdir()
            (root/'output').mkdir()
            review=root/'output'/'review.json'
            review.write_text(json.dumps({'betaBuilds':[old_foss,old_beta,other],'unrelated':'keep'}))
            # The actual public page's payload marker is the one used by the storefront.
            from pending_lists import PAYLOAD
            html=root/'public'/'index.html'
            # Keep unrelated page text and pending records intact.
            html.write_text('<html><script type="application/json" id="cfPendingData">'+
                json.dumps({'betaApps':[old_foss,old_beta,other],'apps':[OTHER],'generatedAt':'before'})+
                '</script><p>keep</p></html>')
            if not PAYLOAD.search(html.read_text()):
                # Use canonical marker from the shared preview writer tests, below.
                self.fail('fixture must use the production preview payload marker')
            updates=stable_preview_retirement(root,{'apps':[OLD,OTHER]},{'apps':[NEW,OTHER,AUX]},{REPO.casefold()})
            self.assertEqual(json.loads(updates[review]),{'betaBuilds':[old_beta,other],'unrelated':'keep'})
            doc=json.loads(PAYLOAD.search(updates[html])[2])
            self.assertEqual(doc['betaApps'],[old_beta,other])
            self.assertEqual(doc['apps'],[OTHER])
            self.assertIn('<p>keep</p>',updates[html])
