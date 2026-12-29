"""Add a full scan to the private checkpoint without ever removing a published app."""
import argparse
import json
from pathlib import Path
import re
import shutil
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'site'))

from fast_release import DISPLAY_FIELDS, display_patch
from apk_signatures import approved_signer_transition
from publish_details import release_index
from pending_lists import augment_files

SITE_FILES=('index.html','details.html','store.css','bootstrap.js','store.js','ar.json','en.json','zh.json',
           'corefetch-icon.png','corefetch-social.png','robots.txt','sitemap.xml','privacy.css','usage.html','about.html','contact.html')
OUTPUTS=('catalog.json','open-source.json','no-source-found.json','source-unverified.json','review.json',
         'fdroid-review.json','izzy-review.json','report.json','runs.json','index.html','summary.md')


def number(value):
    try:
        return int(value)
    except (TypeError,ValueError):
        return None


def merge_row(old,new):
    """Keep the published row whenever the new one is not clearly the same app, same signer, not older."""
    if (old.get('distribution') or 'github')!=(new.get('distribution') or 'github'):
        return old
    if str(old.get('repository','')).casefold()!=str(new.get('repository','')).casefold():
        return old
    signers=(old.get('apk') or {}).get('signerSha256Set')
    if (signers and sorted(signers)!=sorted((new.get('apk') or {}).get('signerSha256Set') or [])
            and not approved_signer_transition(old,new)):
        return old
    before,after=number(old.get('versionCode')),number(new.get('versionCode'))
    if before is not None and (after is None or after<before):
        return old
    row={**old,**new}
    # Descriptions and screenshots follow the same priority rules as targeted updates.
    patch=display_patch(old,new)
    sources={**(old.get('sources') or {}),**(new.get('sources') or {})}
    for field in DISPLAY_FIELDS:
        if field in old and field not in patch:
            row[field]=old[field]
            if field in (old.get('sources') or {}):
                sources[field]=old['sources'][field]
    row.update(patch)
    if sources:
        row['sources']=sources
    if before!=after:
        for key in ('variants','changelog'):
            if key not in new:
                row.pop(key,None)
    return row


def merge_catalog(before,candidate):
    incoming={row['package']:row for row in candidate['apps']}
    if len(incoming)<len(before['apps'])//2:
        raise ValueError('Scan result is far smaller than the published catalog')
    rows=[]
    updated=0
    for old in before['apps']:
        new=incoming.pop(old['package'],None)
        row=old if new is None else merge_row(old,new)
        updated+=int(row!=old)
        rows.append(row)
    added=[row for row in candidate['apps'] if row['package'] in incoming]
    providers={(p.get('package'),p.get('repository')):p for p in before.get('providers') or []}
    # A provider row keeps every published field the new scan did not provide.
    for p in candidate.get('providers') or []:
        key=(p.get('package'),p.get('repository'))
        providers[key]={**providers.get(key,{}),**p}
    merged={**before,**candidate,'apps':rows+added,'providers':list(providers.values())}
    return merged,len(added),updated


def preserve_state(old,new):
    """Restore any repository whose published packages disappeared during the scan."""
    present={app['package'] for row in new['repos'].values() for app in row.get('apps') or []}
    repos=dict(new['repos'])
    restored=0
    for rid,row in old['repos'].items():
        lost={app['package'] for app in row.get('apps') or []}-present
        if rid not in repos or lost:
            repos[rid]=row
            restored+=1
    checked={**(old.get('metadataChecked') or {}),**(new.get('metadataChecked') or {})}
    return {**old,**new,'repos':repos,'metadataChecked':checked},restored


def dump(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--private',type=Path,required=True)
    p.add_argument('--incoming',type=Path,required=True)
    p.add_argument('--site',type=Path,required=True)
    p.add_argument('--base',required=True)
    p.add_argument('--publish',choices=('true','false'),required=True)
    o=p.parse_args(argv)
    if not re.fullmatch('[a-f0-9]{40}',o.base) or (o.incoming/'base-rev').read_text().strip()!=o.base:
        raise SystemExit('Private checkpoint moved; leaving the live catalog unchanged.')
    if json.loads((o.incoming/'plan.json').read_text())!={'kind':'full','repos':[]}:
        raise SystemExit('Dispatch plan does not match checkpoint.')
    public=o.private/'public'
    before=json.loads((public/'catalog.json').read_text())
    candidate=json.loads((o.site/'catalog.json').read_text())
    merged,added,updated=merge_catalog(before,candidate)
    state,restored=preserve_state(json.loads((o.private/'state.json').read_text()),
                                  json.loads((o.incoming/'state.json').read_text()))
    summary=(f'Full scan: {len(before["apps"])} apps before, {len(merged["apps"])} after, '
             f'{added} added, {updated} updated, {restored} repositories restored.')
    if o.publish!='true':
        print(summary+' Preview only; nothing was written.')
        return
    index=release_index(merged)
    keys={row[0].casefold() for row in index['priority']+index['regular']}
    index['metadataChecked']={repo:sha for repo,sha in state['metadataChecked'].items()
                              if repo in keys and re.fullmatch('[a-f0-9]{40}',sha)}
    (o.private/'output').mkdir(exist_ok=True)
    for name in OUTPUTS:
        shutil.copyfile(o.incoming/'output'/name,o.private/'output'/name)
    dump(o.private/'state.json',state)
    dump(public/'catalog.json',merged)
    for name in SITE_FILES:
        if (o.site/name).is_file():
            shutil.copyfile(o.site/name,public/name)
    (public/'release-watch.json').write_text(json.dumps(index,ensure_ascii=True,separators=(',',':')))
    counts=augment_files(public,state,merged['apps'])
    print(summary+f' Queue {counts["queueApps"]}, no stable APK {counts["noApkApps"]}. Saved.')


if __name__=='__main__':
    main()
