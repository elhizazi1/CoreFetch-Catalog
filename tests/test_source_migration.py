import copy
import tempfile
import unittest
from pathlib import Path

from ops import source_migration as m
from ops.full_scan_writer import merge_catalog
import source_migrations as prefs
import gitlab_scan
import gitlab_sync

ID='thor-gitlab-2026-12'
CASE=prefs.approved_migration(ID)


def fixture():
    c=CASE
    old={'package':c['package'],'repository':c['old_repository'],'releaseTag':c['old_release'],
         'versionCode':c['old_version_code'],'name':'Thor','versionName':'1.98.0','sourceType':'source_available',
         'shizukuRole':c['role'],'apk':{'name':c['old_asset'],'download':f"https://github.com/{c['old_repository']}/releases/download/{c['old_release']}/{c['old_asset']}",'sha256':c['old_sha256']}}
    other={'package':'org.example.other','repository':'other/project','apk':{}}
    state=m.bot.randata()
    state['repos']={'1':{'repo':{'name':c['old_repository']},'apps':[old],'last':1}}
    state['selected']={c['package']:c['old_repository']}
    public={'apps':[copy.deepcopy(old),other],'providers':[],'schemaVersion':1}
    item={'project':c['gitlab_project'],'projectId':c['gitlab_project_id'],'package':c['package'],
          'tag':c['release'],'asset':c['asset'],'url':c['asset_url'],'versionCode':c['version_code'],
          'versionName':c['version_name'],'sha256':c['sha256'],'signers':c['signers'],'signature':'verified',
          'size':c['size'],'role':c['role'],'humanRole':c['role'],'sourceSha':c['source_commit'],
          'debuggable':False,'testOnly':False,'split':False,'dexComplete':True,'manifest':['ShizukuProvider'],
          'released':'2026-12-29T15:20:33.060Z','changelog':'Official release'}
    item['verifiedVariants']=[{**{k:item[k] for k in ('project','projectId','package','tag','versionCode','versionName','signature','signers','debuggable','split','testOnly')},
                    'asset':v['asset'],'url':v['asset_url'],'sha256':v['sha256'],'size':v['size']} for v in c['variants']]
    display={'name':'Thor','publisherMetadataMatched':True,'sourceType':'open_source','license':c['license'],
             'icon':m.raw_url(c,c['artwork']['icon']),'banner':m.raw_url(c,c['artwork']['banner']),
             'screenshots':[m.raw_url(c,x) for x in c['artwork']['screenshots']]}
    return state,public,{'item':item,'display':display}


class SourceMigration(unittest.TestCase):
    def test_exact_replacement_and_original_history(self):
        state,public,payload=fixture()
        new,out=m.migrated(ID,CASE,state,public,payload)
        self.assertEqual(new['repos'],state['repos'])
        self.assertEqual(out['apps'][1],public['apps'][1])
        self.assertEqual(len(out['apps']),len(public['apps']))
        self.assertEqual(out['apps'][0]['distribution'],'gitlab')
        self.assertEqual(out['apps'][0]['apk']['sha256'],CASE['sha256'])
        self.assertEqual(out['apps'][0]['screenshots'],payload['display']['screenshots'])
        self.assertEqual(out['apps'][0]['variants'][0]['name'],'store-release.apk')
        self.assertEqual(out['apps'][0]['package'],CASE['package'])
        self.assertEqual(len(prefs.preferred_rows(new)),1)

    def test_reject_wrong_baseline_or_candidate(self):
        for field,val in [('package','wrong.package'),('sha256','a'*64),('sourceSha','b'*40),
                          ('signers',['c'*64]),('debuggable',True),('url','https://example.org/file.apk')]:
            state,public,payload=fixture()
            payload['item'][field]=val
            with self.subTest(field=field),self.assertRaises(ValueError):
                m.migrated(ID,CASE,state,public,payload)
        state,public,payload=fixture()
        state['repos']['1']['apps'][0]['apk']['sha256']='a'*64
        with self.assertRaises(ValueError):
            m.migrated(ID,CASE,state,public,payload)
        state,public,payload=fixture()
        public['apps'].append(copy.deepcopy(public['apps'][0]))
        with self.assertRaises(ValueError):
            m.migrated(ID,CASE,state,public,payload)

    def test_emission_never_returns_retired_github_listing(self):
        state,public,payload=fixture()
        new,out=m.migrated(ID,CASE,state,public,payload)
        run={'at':'2026-12-29T16:00:00Z','newRepositories':0,'newApps':0,'checked':0,'apiRequests':0,'status':'completed'}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            m.bot.emit(new,path,run)
            apps=m.bot.obj(path/'catalog.json')['apps']
            self.assertEqual([(a['package'],a['distribution']) for a in apps],[(CASE['package'],'gitlab')])
        merged,_,_=merge_catalog(out,{'apps':[public['apps'][0],public['apps'][1]]})
        self.assertEqual(merged['apps'][0]['distribution'],'gitlab')

    def test_future_source_must_keep_signer_and_approved_identity(self):
        state,public,payload=fixture()
        new,_=m.migrated(ID,CASE,state,public,payload)
        item=new['gitlab']['results'][CASE['gitlab_project']]
        for fields in ({'signature':'unavailable'},{'signers':['e'*64]},{'package':'other.package'},
                       {'tag':'v2.0-dev-1'},{'versionCode':'1000'}):
            item2={**item,**fields}
            new['gitlab']['results'][CASE['gitlab_project']]=item2
            self.assertEqual(prefs.preferred_rows(new)[0]['versionName'],CASE['version_name'])
        newer={**item,'versionCode':'2000','versionName':'2.0.0','tag':'v2.0.0','sha256':'a'*64}
        new['gitlab']['results'][CASE['gitlab_project']]=newer
        self.assertEqual(prefs.preferred_rows(new)[0]['versionName'],'2.0.0')
        self.assertEqual(prefs.community_entries(new)[0]['preferred_asset'],'foss-release.apk')

    def test_gitlab_dev_tags_not_stable(self):
        self.assertEqual(gitlab_scan.apk_links({'tag_name':'v1.99.2-dev-51','assets':{'links':[{'name':'foss-release.apk','url':CASE['asset_url']}]}}),[])

    def test_sealed_apply_rejects_stale_checkpoint(self):
        import os
        import subprocess
        import sys
        state,public,payload=fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            checkpoint,stage=root/'checkpoint',root/'stage'
            m.bot.save(checkpoint/'state.json',state)
            m.bot.save(checkpoint/'public'/'catalog.json',public)
            m.bot.save(stage/'state.json',payload)
            m.bot.save(stage/'plan.json',{'kind':'reviewed_source_migration','case':ID,'approval':CASE})
            revision='a'*40
            (stage/'base-rev').write_text(revision+'\n')
            env={**os.environ,'COREFETCH_CHECKPOINT_KEY':'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=',
                 'GITHUB_REPOSITORY':'elhizazi1/CoreFetch-Catalog','GITHUB_RUN_ID':'123','GITHUB_RUN_ATTEMPT':'1'}
            sealer=str(m.ROOT/'ops'/'checkpoint_envelope.py')
            envelope,incoming=root/'sealed.bin',root/'incoming'
            subprocess.run([sys.executable,sealer,'seal',str(stage),str(envelope)],env=env,check=True)
            subprocess.run([sys.executable,sealer,'open',str(envelope),str(incoming)],env=env,check=True)
            cmd=[sys.executable,str(m.ROOT/'ops'/'source_migration.py'),'apply','--case',ID,
                 '--checkpoint',str(checkpoint),'--stage',str(incoming),'--base']
            self.assertNotEqual(subprocess.run([*cmd,'b'*40],capture_output=True).returncode,0)
            self.assertEqual(m.bot.obj(checkpoint/'public'/'catalog.json'),public)
            subprocess.run([*cmd,revision],check=True)
            self.assertEqual(m.bot.obj(checkpoint/'public'/'catalog.json')['apps'][0]['distribution'],'gitlab')
