"""Persist two independently verified preview lanes without changing stable rows."""
import argparse
import copy
import datetime as dt
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'site'))
from apk_signatures import verified_signers
from experimental_releases import preview_records
from pending_lists import PAYLOAD
from pending_roles import beta_payload
from release_channels import preview_channels


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def dump(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def identity(row):
    return str(row.get('repository','')).casefold(),row.get('package')


def replace_target(rows,new):
    targets={identity(r) for r in new}
    return list(new)+[r for r in rows if identity(r) not in targets]


def update_html(html,projected,timestamp):
    match=PAYLOAD.search(html)
    if not match or not match[2].strip():
        return html,False
    data=json.loads(match[2])
    if not isinstance(data,dict) or not isinstance(data.get('betaApps',[]),list):
        raise ValueError('Malformed public preview payload')
    data['betaApps']=replace_target(data.get('betaApps',[]),projected)
    data['generatedAt']=timestamp
    safe=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    return html[:match.start(2)]+safe+html[match.end(2):],True


def verified_pair(old,staged,slug):
    matches=[(rid,r) for rid,r in old['repos'].items() if r['repo']['name'].casefold()==slug.casefold() and r.get('apps')]
    if len(matches)!=1 or not preview_channels(slug):raise ValueError('Unapproved preview publisher')
    rid,prior=matches[0]
    fresh=staged['repos'].get(rid)
    if not fresh or fresh.get('repo')!=prior.get('repo') or fresh.get('apps')!=prior.get('apps'):
        raise ValueError('Preview scan changed stable repository data')
    # The standard preview must match an existing package and verified signing key.
    stable={a['package']:verified_signers(a.get('apk')) for a in prior['apps']}
    aux={c['package'] for c in preview_channels(slug).values()}
    records=list(preview_records(fresh))
    primary=[v for v in records if v['package'] in stable and stable[v['package']]
             and stable[v['package']]==verified_signers(v.get('apk'))]
    extras=[v for v in records if v['package'] in aux]
    if (len(primary)!=1 or len(extras)!=len(aux) or {v['package'] for v in extras}!=aux
            or len(records)!=1+len(aux) or any(v.get('repository','').casefold()!=slug.casefold() for v in records)):
        raise ValueError('Preview package and certificate coverage failed')
    projected=beta_payload({'betaBuilds':records})
    if {identity(v) for v in projected}!={identity(v) for v in records}:
        raise ValueError('Public preview validation failed')
    next_state=copy.deepcopy(old)
    for key in ('betaReleaseRecord','auxiliaryPreviewRecords','betaProbe'):
        next_state['repos'][rid][key]=copy.deepcopy(fresh[key])
    return next_state, records, projected


def publish(private,incoming,base,repo):
    if not re.fullmatch('[a-f0-9]{40}',base) or (incoming/'base-rev').read_text().strip()!=base:
        raise ValueError('Private checkpoint moved')
    if read(incoming/'plan.json')!={'kind':'preview','repos':[repo]}:
        raise ValueError('Preview dispatch plan mismatch')
    state_path=private/'state.json'
    next_state, records, projected=verified_pair(read(state_path),read(incoming/'state.json'),repo)
    review_path=private/'output'/'review.json'
    review=read(review_path)
    if not isinstance(review,dict) or not isinstance(review.get('betaBuilds',[]),list):raise ValueError('Invalid review snapshot')
    updated_review={**review,'betaBuilds':replace_target(review.get('betaBuilds',[]),records)}
    public=private/'public'
    catalog_path=public/'catalog.json'
    catalog=read(catalog_path)
    if catalog.get('schemaVersion')!=1 or not isinstance(catalog.get('apps'),list):raise ValueError('Invalid catalog')
    timestamp=dt.datetime.now(dt.timezone.utc).isoformat()
    updated_catalog={**catalog,'generatedAt':timestamp}
    pages={}
    for name in ('index.html','details.html'):
        path=public/name
        if path.is_file():
            updated,found=update_html(path.read_text(encoding='utf-8'),projected,timestamp)
            if found:pages[path]=updated
    if public/'index.html' not in pages:raise ValueError('Public catalog has no preview payload')
    # All validation happens before writes. Stable rows, providers, moderation and
    # unrelated repository state are retained exactly. The workflow commits all
    # outputs atomically to the checked-out data branch, never to main.
    dump(state_path,next_state)
    dump(review_path,updated_review)
    dump(catalog_path,updated_catalog)
    for path,html in pages.items():path.write_text(html,encoding='utf-8')
    return len(projected),len(catalog['apps'])


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--private',type=Path,required=True)
    p.add_argument('--incoming',type=Path,required=True)
    p.add_argument('--base',required=True)
    p.add_argument('--repo',required=True)
    o=p.parse_args()
    count,stable=publish(o.private,o.incoming,o.base,o.repo)
    print(f'Verified previews: {count}; {stable} stable catalog entries retained.')


if __name__=='__main__':
    main()
