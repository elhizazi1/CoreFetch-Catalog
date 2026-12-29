"""Optional GitLab provider. Off unless COREFETCH_GITLAB is on (or true).

Reuses the read-only preview analysis (gitlab_scan). Every APK is downloaded, signature-verified and run
through the same role rules as GitHub releases. Verified Shizuku apps become catalog rows with
distribution=gitlab; everything else with a real APK is listed as "dependency unconfirmed".
Results are cached per project and release asset, so unchanged releases are never downloaded again.
"""
import os
import re
import time
import urllib.parse
from datetime import datetime, timezone

import gitlab_scan as scan

ROLES = ('mandatory', 'optional', 'secondary')
PACKAGE = re.compile(r'^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+$')
PROJECT = re.compile(r'^[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+$')
TAG = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.()+/-]{0,95}$')
NEW_DOWNLOADS = 12


def enabled():
    return os.environ.get('COREFETCH_GITLAB', '').strip().lower() in ('on', 'true', '1', 'yes')


def release_url(project, tag):
    return f'https://{scan.HOST}/{project}/-/releases/{tag}'


def usable(item):
    return (isinstance(item, dict) and 'error' not in item and PROJECT.match(str(item.get('project', '')))
            and PACKAGE.match(str(item.get('package', ''))) and TAG.match(str(item.get('tag', '')))
            and scan.trusted_url(item.get('url')))


def refresh(old, client=None, budget=NEW_DOWNLOADS, community=()):
    """Return the new GitLab checkpoint. Never raises for network problems: keeps the old results."""
    import bot
    old = old if isinstance(old, dict) else {}
    results = dict(old.get('results') or {})
    client = client or scan.Client(os.environ.get('COREFETCH_GITLAB_TOKEN'), time.time() + 600)
    fresh = downloads = failed = 0
    projects = scan.candidates(client)
    roles = {}
    preferred_assets = {}
    preferred_variants = {}
    known = {p['path_with_namespace'].casefold() for p in projects}
    for entry in community:
        path = str(entry.get('ref') or '')
        if not PROJECT.match(path):
            continue
        roles[path.casefold()] = entry.get('role') if entry.get('role') in ROLES else None
        if isinstance(entry.get('preferred_asset'), str):
            preferred_assets[path.casefold()] = entry['preferred_asset']
        if isinstance(entry.get('preferred_variants'), list):
            preferred_variants[path.casefold()] = set(entry['preferred_variants'])
        if path.casefold() not in known:
            found = client.get('/projects/' + urllib.parse.quote(path, safe=''))
            if isinstance(found, dict) and found.get('id') and not scan.is_spam(found.get('path_with_namespace')):
                projects.append(dict(found, via='community'))
                known.add(path.casefold())
    if not projects:
        return {**old, 'stats': {**(old.get('stats') or {}), 'status': 'cached' if results else 'unavailable'}}
    live = set()
    for project in projects:
        path = project['path_with_namespace']
        live.add(path)
        releases = client.get(f"/projects/{project['id']}/releases?per_page=5") or []
        asset = preferred_assets.get(path.casefold())
        picked = next(((r, links[0]) for r in releases
                       if (links := [link for link in scan.apk_links(r, bot.DEBUG)
                                     if not asset or link['name'] == asset])), None)
        if not picked:
            results.pop(path, None)
            continue
        release, link = picked
        before = results.get(path) or {}
        expected_variants = {a['name'] for a in scan.apk_links(release, bot.DEBUG)
                             if a['name'] in preferred_variants.get(path.casefold(), set())}
        existing_variants = {a.get('asset') for a in before.get('verifiedVariants', []) if isinstance(a, dict)}
        if (before.get('tag') == release.get('tag_name') and before.get('url') == link['url'] and usable(before)
                and expected_variants.issubset(existing_variants)):
            before['stars'] = project.get('star_count', 0)
            before['humanRole'] = roles.get(path.casefold())
            continue
        if downloads >= budget or time.time() > client.deadline:
            continue
        downloads += 1
        try:
            results[path] = scan.analyse(client, project, release, link)
            variants = []
            for variant in scan.apk_links(release, bot.DEBUG):
                if variant['name'] not in preferred_variants.get(path.casefold(), set()):
                    continue
                if downloads >= budget or time.time() > client.deadline:
                    break
                downloads += 1
                try:
                    variants.append(scan.analyse(client, project, release, variant))
                except (OSError, ValueError, KeyError):
                    failed += 1
            if path.casefold() in preferred_variants:
                results[path]['verifiedVariants'] = variants
            results[path]['humanRole'] = roles.get(path.casefold())
            fresh += 1
        except (OSError, ValueError, KeyError) as error:
            failed += 1
            print(f'gitlab {path}: {type(error).__name__}', flush=True)
    results = {k: v for k, v in results.items() if usable(v) and (k in live or not live)}
    return {'results': results, 'checkedAt': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'stats': {'status': 'ok', 'projects': len(projects), 'tracked': len(results), 'new': fresh,
                      'failed': failed, 'apkDownloads': downloads}}


def _text(value, limit):
    return re.sub(r'\s+', ' ', str(value or '')).strip()[:limit]


def catalog_row(item):
    """A catalog row for one verified Shizuku app, or None."""
    role = item.get('humanRole') if item.get('humanRole') in ROLES else item.get('role')
    if not usable(item) or role not in ROLES or item.get('signature') != 'verified':
        return None
    blurb = _text(item.get('description'), 400) or _text(item.get('name') or item['project'], 100)
    apk = {'download': item['url'], 'name': _text(item.get('asset'), 120) or 'app.apk',
           'sha256': item.get('sha256') or '', 'signatureStatus': 'verified',
           'signerSha256Set': [s for s in item.get('signers') or [] if re.fullmatch('[0-9a-f]{64}', str(s))],
           **(item.get('sdk') or {})}
    if isinstance(item.get('size'), int):
        apk['size'] = item['size']
    if item.get('permissions'):
        apk['manifestPermissions'] = item['permissions']
    if isinstance(item.get('versionCode'), (int, str)):
        apk['versionCode'] = item['versionCode']
    return {'package': item['package'], 'name': _text(item.get('name'), 80) or item['project'].split('/')[-1],
            'repository': '', 'distribution': 'gitlab', 'sourceType': 'source_unverified', 'license': '',
            'shizukuRole': role, 'shortDescription': blurb[:280], 'longDescription': blurb,
            'versionName': _text(item.get('versionName'), 60) or item['tag'],
            'versionCode': item['versionCode'] if isinstance(item.get('versionCode'), (int, str)) else '',
            'publishedAt': _text(item.get('released'), 40), 'releaseTag': item['tag'],
            'releaseUrl': release_url(item['project'], item['tag']), 'apk': apk, 'embeddedIcon': '', 'variants': []}


def rows(state, taken):
    """Catalog rows for verified apps; GitHub (or any earlier source) wins a package overlap."""
    out = {}
    for item in sorted((state.get('results') or {}).values(), key=lambda r: -(r.get('stars') or 0)):
        row = catalog_row(item)
        if row and row['package'] not in taken and row['package'] not in out:
            out[row['package']] = row
    return list(out.values())


def _apk(item):
    apk = {'download': item['url'], 'name': _text(item.get('asset'), 120) or 'app.apk', 'sha256': item.get('sha256') or ''}
    if item.get('signature') == 'verified':
        apk.update(signatureStatus='verified',
                   signerSha256Set=[x for x in item.get('signers') or [] if re.fullmatch('[0-9a-f]{64}', str(x))])
    apk.update(item.get('sdk') or {})
    if isinstance(item.get('size'), int):
        apk['size'] = item['size']
    if item.get('permissions'):
        apk['manifestPermissions'] = item['permissions']
    return apk


def unconfirmed(state, taken):
    """Cards (existing store keys only) for GitLab APKs without a confirmed Shizuku role, with their download."""
    out = {}
    for item in sorted((state.get('results') or {}).values(), key=lambda r: -(r.get('stars') or 0)):
        if not usable(item) or item.get('package') in taken or item['package'] in out:
            continue
        if (item.get('humanRole') in ROLES or item.get('role') in ROLES) and item.get('signature') == 'verified':
            continue
        blurb = _text(item.get('description'), 400)
        card = {'package': item['package'], 'repository': '', 'distribution': 'gitlab', 'unconfirmed': True,
                'pendingReview': True, 'shizukuRole': 'unclassified', 'sourceType': 'source_unverified',
                'name': _text(item.get('name'), 80) or item['project'].split('/')[-1],
                'shortDescription': blurb[:280], 'longDescription': blurb, 'githubStars': 0, 'license': '',
                'versionName': _text(item.get('versionName'), 60) or item['tag'], 'releaseTag': item['tag'],
                'releaseUrl': release_url(item['project'], item['tag']), 'apk': _apk(item),
                'publishedAt': _text(item.get('released'), 40)}
        if isinstance(item.get('versionCode'), (int, str)):
            card['versionCode'] = item['versionCode']
        out[item['package']] = card
    return list(out.values())
