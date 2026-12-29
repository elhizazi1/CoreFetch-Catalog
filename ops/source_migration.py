"""Preview/apply an approved source migration, preserving the exact old listing history."""
import argparse
import copy
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import urllib.request
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'site')]
import bot
import gitlab_scan
import gitlab_sync
import source_migrations as prefs
from apk_signatures import command, verify_signers, verified_signers
from build_public import build
from developer_metadata import developer_profile
from publish_details import release_index
from publisher_display import project_publisher_details
from PIL import Image


class Rejected(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise Rejected(message)


def old_identity(case, app):
    apk = app.get('apk') or {}
    return (app.get('package') == case['package']
        and str(app.get('repository', '')).casefold() == case['old_repository'].casefold()
        and (app.get('distribution') or 'github') == 'github'
        and app.get('releaseTag') == case['old_release']
        and str(app.get('versionCode')) == case['old_version_code']
        and apk.get('name') == case['old_asset']
        and apk.get('download') == f"https://github.com/{case['old_repository']}/releases/download/{case['old_release']}/{case['old_asset']}"
        and (not apk.get('sha256') or apk['sha256'] == case['old_sha256'])
        and (not apk.get('signerSha256Set') or verified_signers(apk) == tuple(sorted(case['signers']))))


def baseline(case, state, public):
    pkg = case['package']
    app = [a for a in public['apps'] if a.get('package') == pkg]
    require(len(app) == 1 and old_identity(case, app[0]), 'Published old source no longer matches')
    prior = [a for r in state['repos'].values() for a in r.get('apps', []) if a.get('package') == pkg]
    require(len(prior) == 1 and old_identity(case, prior[0])
            and prior[0]['apk'].get('sha256') == case['old_sha256'],
            'Old private APK identity could not be established')
    require(pkg not in prefs.active(state), 'Source migration already applied')
    return app[0]


def raw_url(case, path):
    require(isinstance(path, str) and re.fullmatch(r'[A-Za-z0-9_./-]+', path)
            and all(part not in ('', '.', '..') for part in path.split('/')),
            'Untrusted repository artwork path')
    return f"https://gitlab.com/{case['gitlab_project']}/-/raw/{case['source_commit']}/{path}"


def verify_apk(case, path, version):
    sig = verify_signers(path)
    require(sig.get('status') == 'verified' and tuple(sorted(sig.get('signerSha256Set') or [])) == tuple(sorted(case['signers'])), 'APK signature did not match')
    b = bot.inspect('apk', path)
    require(b.get('package') == case['package'] and str(b.get('versionCode')) == version
        and b.get('debuggable') is False and b.get('testOnly') is False and b.get('split') is False
        and b.get('dexComplete') is True, 'APK identity or safety checks failed')
    return b


def validate_art(client, case, path, directory):
    url = raw_url(case, path)
    f = directory / 'artwork.png'
    client.download(url, f, limit=10*1024**2)
    with Image.open(f) as im:
        require(im.format in ('PNG', 'JPEG', 'WEBP') and 0 < im.width * im.height <= 30000000, 'Invalid artwork')
        im.verify()
    return url


def display_data(case, client, directory, old, manifest, source_type):
    def image(path):
        return validate_art(client, case, path, directory)
    art = case['artwork']
    details = copy.deepcopy(old.get('publisherDetails') or {})
    from publisher_display import merge_publisher_details
    declared = {'default': {k: manifest[k] for k in ('developer_message','app_website') if k in manifest}}
    if isinstance(manifest.get('locales'), dict):
        declared.update(manifest['locales'])
    # The upstream manifest still includes obsolete GitHub URLs. Replace
    # only with assets actually fetched from the approved GitLab commit.
    for locale in list(declared):
        if isinstance(declared[locale], dict):
            declared[locale] = {k:v for k,v in declared[locale].items() if k not in ('icon_url','banner_url')}
    details = merge_publisher_details(details, project_publisher_details(declared))
    for value in details.values():
        if isinstance(value, dict):
            for field in ('icon_url','banner_url'):
                if 'github' in str(value.get(field,'')):
                    value.pop(field,None)
    developer = developer_profile(manifest.get('developer'))
    developer.pop('account_url', None)
    if 'socials' in developer:
        developer['socials'].pop('github', None)
    developer['banner_url'] = image(art['developer_banner'])
    return {
        'name': str(manifest.get('app_name') or old['name'])[:110],
        'shortDescription': str(manifest.get('short_description') or old.get('shortDescription',''))[:280],
        'longDescription': str(manifest.get('detailed_description') or old.get('longDescription',''))[:6000],
        'category': str(manifest.get('category') or old.get('category',''))[:100],
        'sourceType': source_type, 'license': case['license'],
        'icon': image(art['icon']), 'banner': image(art['banner']),
        'screenshots': [image(p) for p in art['screenshots']],
        'publisherMetadataMatched': True,
        'publisherDetails': project_publisher_details(details),
        'developerProfile': developer,
    }


def scan(case, state, public):
    old = baseline(case, state, public)
    require(command() and os.getenv('COREFETCH_VERIFY_APK_SIGNATURE') != '0', 'APK verifier unavailable')
    client = gitlab_scan.Client(os.environ.get('COREFETCH_GITLAB_TOKEN'), time.time() + 12*60)
    project = client.get('/projects/' + str(case['gitlab_project_id']))
    require(isinstance(project,dict) and project.get('id') == case['gitlab_project_id']
            and project.get('path_with_namespace') == case['gitlab_project']
            and project.get('visibility') == 'public' and not project.get('archived'), 'GitLab project identity differs')
    releases = client.get(f"/projects/{case['gitlab_project_id']}/releases?per_page=5") or []
    candidates = [(r, a) for r in releases for a in gitlab_scan.apk_links(r, bot.DEBUG)
                  if a['name'] == case['asset']]
    require(candidates, 'No eligible official APK')
    release, asset = candidates[0]
    require(release.get('tag_name') == case['release'] and (release.get('commit') or {}).get('id') == case['source_commit']
        and asset['url'] == case['asset_url'], 'Latest stable source or APK differs from the approved case')
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        # Old archived bytes must match the original APK's internal digest.
        old_file=p/'old.apk'
        req=urllib.request.Request(case['old_archive'],headers={'User-Agent':'CoreFetch-source-migration'})
        with urllib.request.urlopen(req, timeout=45) as response:
            require(urlsplit(response.geturl()).hostname == urlsplit(case['old_archive']).hostname, 'Unexpected archival host')
            data=response.read(50*1024**2+1)
        require(len(data)<=50*1024**2 and hashlib.sha256(data).hexdigest()==case['old_sha256'], 'Archived old APK hash differs')
        old_file.write_bytes(data)
        verify_apk(case,old_file,case['old_version_code'])
        new_file=p/'new.apk'
        digest=client.download(asset['url'],new_file)
        require(digest==case['sha256'] and new_file.stat().st_size==case['size'], 'New APK hash or size differs')
        b=verify_apk(case,new_file,case['version_code'])
        require(b.get('versionName')==case['version_name'], 'New APK version differs')
        archive=p/'source.zip'
        client.download(f"https://gitlab.com/api/v4/projects/{case['gitlab_project_id']}/repository/archive.zip?sha={case['source_commit']}",archive,limit=160*1024**2)
        src=bot.inspect('source',archive)
        role,evidence=bot.role(src,b,{})
        require(role==case['role'] and bot.proven_usage(evidence), 'Matching source does not verify Shizuku role')
        source_type=bot.source_kind(src,case['package'],case['license'])
        require(source_type=='open_source','Matching source identity or license could not be verified')
        manifest_file=p/'shizu_store.json'
        client.download(raw_url(case,'shizu_store.json'),manifest_file,limit=1024**2)
        manifest=bot.publisher_entry(manifest_file.read_text(),case['package'])
        require(manifest and manifest.get('license') == case['license'], 'Publisher metadata does not match the verified APK')
        display=display_data(case,client,p,old,manifest,source_type)
        item={'project':case['gitlab_project'],'projectId':case['gitlab_project_id'],'name':display['name'],
              'description':display['shortDescription'],'released':release['released_at'],'tag':case['release'],
              'asset':case['asset'],'url':case['asset_url'],'package':case['package'],
              'versionName':case['version_name'],'versionCode':case['version_code'],'signature':'verified',
              'signers':case['signers'],'sha256':digest,'size':case['size'],'role':role,'humanRole':role,
              'manifest':b.get('manifest',[]),'permissions':b.get('manifestPermissions',[]),
              'debuggable':False,'split':False,'testOnly':False,'dexComplete':True,
              'sdk':{k:b[k] for k in ('minSdkVersion','targetSdkVersion') if isinstance(b.get(k),int)},
              'sourceSha':case['source_commit'],'changelog':str(release.get('description') or '')[:6000]}
        item['verifiedVariants']=[]
        for v in case.get('variants', []):
            matching=[a for a in gitlab_scan.apk_links(release,bot.DEBUG) if a['name']==v['asset'] and a['url']==v['asset_url']]
            require(len(matching)==1,'Approved variant is missing')
            file=p/'variant.apk'
            require(client.download(v['asset_url'],file)==v['sha256'] and file.stat().st_size==v['size'],'Variant bytes differ')
            vb=verify_apk(case,file,case['version_code'])
            require(vb.get('versionName')==case['version_name'],'Variant version differs')
            item['verifiedVariants'].append({**{k:item[k] for k in ('project','projectId','package','tag','versionCode','versionName','signature','signers','debuggable','split','testOnly')},
                'asset':v['asset'],'url':v['asset_url'],'sha256':v['sha256'],'size':v['size'],
                'sdk':{k:vb[k] for k in ('minSdkVersion','targetSdkVersion') if isinstance(vb.get(k),int)},
                'permissions':vb.get('manifestPermissions',[])})
    return {'item':item,'display':display}


def validate(case,payload):
    item,display=payload['item'],payload['display']
    require(prefs.usable_result(case,item) and item.get('tag')==case['release']
            and item.get('sourceSha')==case['source_commit'] and item.get('sha256')==case['sha256']
            and item.get('size')==case['size'] and item.get('url')==case['asset_url']
            and str(item.get('versionCode'))==case['version_code'] and item.get('versionName')==case['version_name']
            and item.get('role')==case['role'],'Verified candidate does not match approved identity')
    variants=prefs.verified_variants(case,item)
    expected={v['asset']:(v['asset_url'],v['sha256'],v['size']) for v in case.get('variants',[])}
    require({v['name']:(v['download'],v['sha256'],v['size']) for v in variants}==expected,
            'Approved variant evidence differs')
    require(set(display).issubset(prefs.DISPLAY_FIELDS) and display.get('publisherMetadataMatched') is True
            and display.get('sourceType')=='open_source' and display.get('license')==case['license'],
            'Display metadata did not pass validation')
    art=case['artwork']
    require(display.get('icon')==raw_url(case,art['icon']) and display.get('banner')==raw_url(case,art['banner'])
            and display.get('screenshots')==[raw_url(case,p) for p in art['screenshots']],
            'Approved artwork does not match projected sources')
    return item


def migrated(case_id,case,state,public,payload):
    baseline(case,state,public)
    item=validate(case,payload)
    new=copy.deepcopy(state)
    new.setdefault('sourceMigrations',{})[case['package']]={'case':case_id,'lastGood':copy.deepcopy(item),
                                                            'display':copy.deepcopy(payload['display'])}
    new.setdefault('gitlab',{}).setdefault('results',{})[case['gitlab_project']]=copy.deepcopy(item)
    rows=[r for r in prefs.preferred_rows(new) if r['package']==case['package']]
    require(len(rows)==1,'Preferred source could not be constructed')
    now=dt.datetime.now(dt.timezone.utc).isoformat()
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'candidate.json'
        bot.save(path,{'schemaVersion':1,'generatedAt':now,'apps':rows})
        build(path,Path(tmp)/'site')
        projected=[a for a in bot.obj(Path(tmp)/'site'/'catalog.json')['apps'] if a.get('package')==case['package']]
    require(len(projected)==1 and projected[0].get('distribution')=='gitlab'
            and projected[0]['apk'].get('download')==case['asset_url']
            and projected[0]['apk'].get('sha256')==case['sha256']
            and verified_signers(projected[0]['apk'])==tuple(sorted(case['signers']))
            and {v['name'] for v in projected[0].get('variants',[])}=={v['asset'] for v in case.get('variants',[])},
            'Public projection did not preserve verified APK')
    out={**public,'generatedAt':now,'apps':[projected[0] if a.get('package')==case['package'] else a for a in public['apps']]}
    require(len(out['apps'])==len(public['apps']),'Catalog count changed')
    return new,out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('scan','apply'))
    p.add_argument('--case',required=True)
    p.add_argument('--checkpoint',type=Path,required=True)
    p.add_argument('--stage',type=Path,required=True)
    p.add_argument('--base',required=True)
    args=p.parse_args()
    case=prefs.approved_migration(args.case)
    require(re.fullmatch('[0-9a-f]{40}',args.base),'Invalid checkpoint revision')
    state=bot.obj(args.checkpoint/'state.json')
    public=bot.obj(args.checkpoint/'public'/'catalog.json')
    plan={'kind':'reviewed_source_migration','case':args.case,'approval':case}
    if args.mode=='scan':
        payload=scan(case,state,public)
        migrated(args.case,case,state,public,payload)
        args.stage.mkdir(parents=True,exist_ok=False)
        bot.save(args.stage/'state.json',payload)
        bot.save(args.stage/'plan.json',plan)
        (args.stage/'base-rev').write_text(args.base+'\n')
        print('Verified approved source migration candidate; no catalog data written.')
        return
    require((args.stage/'base-rev').read_text().strip()==args.base
            and bot.obj(args.stage/'plan.json')==plan,'Checkpoint or approved migration changed')
    new,out=migrated(args.case,case,state,public,bot.obj(args.stage/'state.json'))
    index=release_index(out)
    keys={r[0].casefold() for r in index['priority']+index['regular']}
    index['metadataChecked']={repo:sha for repo,sha in (new.get('metadataChecked') or {}).items()
                              if repo in keys and re.fullmatch('[0-9a-f]{40}',sha)}
    bot.save(args.checkpoint/'state.json',new)
    bot.save(args.checkpoint/'public'/'catalog.json',out)
    bot.save(args.checkpoint/'public'/'release-watch.json',index)
    print(f"Replaced exactly one verified app; {len(public['apps'])-1} other apps retained.")


if __name__=='__main__':
    try:
        main()
    except Rejected as exc:
        print('Migration rejected: '+str(exc),file=sys.stderr)
        raise SystemExit(1) from None
