import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import bot
import experimental_releases as x
from ops.preview_writer import publish, verified_pair, update_html
from release_channels import preview_channels
from test_catalog import BINARY, INFO
from test_release_channels import release, REPO

STD='xyz.siwane.shizucorefetch'
FOSS='xyz.siwane.shizucorefetch.fdroid'
CERT=next(iter(preview_channels(REPO).values()))['signerSha256']
SIG={'status':'verified','signerSha256Set':[CERT]}
STABLE={'package':STD,'repository':REPO,'name':'ShizuCoreFetch','releaseTag':'v2.5.4',
        'apk':{'signatureStatus':'verified','signerSha256Set':[CERT]}}


class Fake:
    def __init__(self):
        self.downloads=[]
    def download(self,url,path,limit):
        self.downloads.append(url)
        data=b'foss' if url.endswith('app-foss.apk') else b'standard'
        path.write_bytes(data)
        return hashlib.sha256(data).hexdigest()


def candidates():
    out=[]
    for tag,name,data in (('foss-v2.5.5-preview.1','app-foss.apk',b'foss'),('v2.5.5-beta.5','app-release-sign.apk',b'standard')):
        r=release(REPO,tag,name,True)
        r['assets'][0]['size']=len(data)
        r['assets'][0]['digest']='sha256:'+hashlib.sha256(data).hexdigest()
        out.append(r)
    return out


def verify_row():
    row={'repo':dict(INFO,name=REPO),'apps':[copy.deepcopy(STABLE)]}
    api=Fake()
    budget={'downloads':0,'maxDownloads':5,'newVerified':0,'errors':0}
    with patch.object(x,'verify_signers',return_value=SIG):
        x.stage_beta(api,row,candidates(),budget,lambda kind,p:dict(BINARY,package=FOSS if p.read_bytes()==b'foss' else STD),bot.role,bot.proven_usage)
    return row,api,budget


class AuxiliaryPreviewTests(unittest.TestCase):
    def test_two_signed_previews_independent(self):
        row,api,budget=verify_row()
        self.assertEqual(budget['newVerified'],2)
        self.assertEqual({v['package'] for v in x.preview_records(row)},{STD,FOSS})
        self.assertEqual([v['releaseTag'] for v in x.preview_records(row)],['v2.5.5-beta.5','foss-v2.5.5-preview.1'])
        self.assertEqual(row['apps'],[STABLE])
        self.assertEqual(len(api.downloads),2)

    def test_auxiliary_wrong_package_or_signer_rejected(self):
        r=candidates()[0]
        ch=next(iter(preview_channels(REPO).values()))
        with patch.object(x,'verify_signers',return_value=SIG):
            status,rec=x.inspect_beta(Fake(),dict(INFO,name=REPO),r,r['assets'][0],lambda k,p:dict(BINARY,package=STD),
                                      bot.role,bot.proven_usage,[STABLE],None,ch)
        self.assertEqual((status,rec),('wrong_identity',None))
        with patch.object(x,'verify_signers',return_value={'status':'verified','signerSha256Set':['a'*64]}):
            status,rec=x.inspect_beta(Fake(),dict(INFO,name=REPO),r,r['assets'][0],lambda k,p:dict(BINARY,package=FOSS),
                                      bot.role,bot.proven_usage,[STABLE],None,ch)
        self.assertEqual((status,rec),('wrong_identity',None))

    def test_targeted_writer_preserves_stable_and_unrelated_previews(self):
        fresh,_,_=verify_row()
        prior={'repo':dict(INFO,name=REPO),'apps':[copy.deepcopy(STABLE)],'last':1}
        other={'repo':{'name':'another/repo'},'apps':[]}
        base={'repos':{'1':prior,'2':other},'selected':{'x':'y'}}
        staged={'repos':{'1':fresh,'2':{'changed':True}},'selected':{'changed':'scope'}}
        fresh['betaProbe']=100
        old_preview={'repository':'other/repo','package':'dev.example.other','betaRelease':True}
        catalog={'schemaVersion':1,'generatedAt':'old','apps':[STABLE],'providers':[{'p':'provider'}],
                 'moderation':{'schemaVersion':1,'blockedAppIds':[]}}
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);private=root/'private';incoming=root/'in'
            (private/'output').mkdir(parents=True);(private/'public').mkdir();incoming.mkdir()
            def save(p,v):p.write_text(json.dumps(v))
            save(private/'state.json',base);save(incoming/'state.json',staged)
            save(private/'public'/'catalog.json',catalog)
            save(private/'output'/'review.json',{'betaBuilds':[old_preview],'other':[1]})
            payload={'apps':[{'name':'pending'}],'betaApps':[old_preview],'queueApps':[2]}
            html='<script type="application/json" id="cfPendingData">'+json.dumps(payload)+'</script>'
            (private/'public'/'index.html').write_text(html)
            (incoming/'base-rev').write_text('a'*40)
            save(incoming/'plan.json',{'kind':'preview','repos':[REPO]})
            n,stable_count=publish(private,incoming,'a'*40,REPO)
            self.assertEqual((n,stable_count),(2,1))
            data=json.loads((private/'public'/'catalog.json').read_text())
            self.assertEqual({k:v for k,v in data.items() if k!='generatedAt'},
                             {k:v for k,v in catalog.items() if k!='generatedAt'})
            stored=json.loads((private/'state.json').read_text())
            self.assertEqual(stored['repos']['2'],other)
            self.assertEqual(stored['selected'],base['selected'])
            self.assertEqual(stored['repos']['1']['apps'],[STABLE])
            review=json.loads((private/'output'/'review.json').read_text())
            self.assertIn(old_preview,review['betaBuilds'])
            self.assertEqual(review['other'],[1])
            text=(private/'public'/'index.html').read_text()
            parsed=json.loads(text.split('>')[1].split('<')[0])
            self.assertEqual(len(parsed['betaApps']),3)
            self.assertIn(old_preview,parsed['betaApps'])
            self.assertEqual(parsed['apps'],payload['apps'])
            self.assertEqual(parsed['queueApps'],payload['queueApps'])

    def test_wrong_package_or_stable_changes_cannot_publish(self):
        fresh,_,_=verify_row()
        fresh['betaProbe']=1
        old={'repos':{'1':{'repo':dict(INFO,name=REPO),'apps':[STABLE]}}}
        broken=copy.deepcopy(fresh);broken['apps']=[]
        with self.assertRaises(ValueError):verified_pair(old,{'repos':{'1':broken}},REPO)
        broken=copy.deepcopy(fresh)
        broken['auxiliaryPreviewRecords']['foss-v']['lastGood']['package']='com.wrong.package'
        with self.assertRaises(ValueError):verified_pair(old,{'repos':{'1':broken}},REPO)

if __name__=='__main__':
    unittest.main()
