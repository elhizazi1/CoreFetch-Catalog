"""Targeted verification of independent prerelease channels; no stable app writes."""
import argparse
import datetime as dt
import os
from pathlib import Path
import time

from apk_signatures import command as signer_command, verified_signers
from bot import Github, REPO, emit, inspect, obj, proven_usage, role, save
from experimental_releases import preview_records, stage_beta
from release_channels import preview_channels


def refresh(api, state, slug, stamp):
    rows=[r for r in state['repos'].values() if r['repo']['name'].casefold()==slug.casefold()
          and r.get('apps')]
    if len(rows)!=1 or not preview_channels(slug):
        raise ValueError('Repository is not an indexed, approved preview-channel publisher')
    row,=rows
    releases,_=api.get('/repos/'+row['repo']['name']+'/releases?per_page=20')
    if not isinstance(releases,list):
        raise ValueError('Release feed unavailable')
    budget={'downloads':0,'maxDownloads':5,'newVerified':0,'errors':0}
    stage_beta(api,row,releases,budget,inspect,role,proven_usage)
    records=list(preview_records(row))
    stable={a['package']:verified_signers(a.get('apk')) for a in row['apps']}
    auxiliary={c['package'] for c in preview_channels(slug).values()}
    primary=[v for v in records if v['package'] in stable and stable[v['package']]
             and stable[v['package']]==verified_signers(v.get('apk'))]
    extras=[v for v in records if v['package'] in auxiliary]
    if len(primary)!=1 or len(extras)!=len(auxiliary) or {v['package'] for v in extras}!=auxiliary:
        raise ValueError('All requested previews must have verified package and signing identity')
    row['betaProbe']=stamp
    return budget


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--workspace',type=Path,required=True)
    p.add_argument('--repo',required=True)
    o=p.parse_args()
    if not REPO.fullmatch(o.repo) or not preview_channels(o.repo):
        p.error('Choose exactly one approved preview-channel repository.')
    if not signer_command() or os.getenv('COREFETCH_VERIFY_APK_SIGNATURE')=='0':
        p.error('Real APK signature verification is required.')
    os.environ['COREFETCH_REQUIRE_APK_SIGNATURE']='1'
    state_path=o.workspace/'state.json'
    state=obj(state_path)
    now=dt.datetime.now(dt.timezone.utc)
    api=Github(os.getenv('GH_TOKEN',''),30,time.monotonic()+160)
    budget=refresh(api,state,o.repo,int(now.timestamp()))
    emit(state,o.workspace/'output',{
        'at':now.isoformat(),'checked':1,'apiRequests':api.calls,'newRepositories':0,'newApps':0,
        'results':{'preview_verified':1},'status':'Targeted previews verified','mode':'preview_release',
        'betaScan':budget,
    })
    save(state_path,state)


if __name__=='__main__':
    main()
