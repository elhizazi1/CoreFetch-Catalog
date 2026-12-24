"""Queue and no-stable-APK lists for the store page. Display data only, never catalog.json."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from artwork import embedded_icon, web_art
from apk_signatures import verified_signers
from experimental_releases import ASSET, BETA, REJECT, exact_github, safe_tag
from manifest_permissions import copy_manifest_fields

PAYLOAD = re.compile(r'(<script type="application/json" id="cfPendingData">)([^<]*(?:<(?!/script>)[^<]*)*)(</script>)')
SLUG = re.compile(r'^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}$')
LIMIT = 500
# Repositories without an APK are mostly libraries or lists, so they are not shown by default.
SHOW_NO_APK = False
SHOW_QUEUE = False
SHOW_UNCONFIRMED = True
PACKAGE = re.compile(r'^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+$')
TAG = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.()+-]{0,95}$')


def _assets(row):
    """{assetId: (tag, name, size, updated)} from the release marker."""
    marker = row.get('workMarker') or row.get('marker')
    out = {}
    for item in marker if isinstance(marker, list) else []:
        if isinstance(item, list) and len(item) >= 7:
            out[str(item[2])] = (str(item[1]), item[6], item[5], item[4])
    return out


def _candidates(row):
    """One dict per analysed, non-debug APK of a repository."""
    assets = _assets(row)
    tag = next(iter(assets.values()))[0] if assets else ''
    for key, binary in (row.get('binaryCache') or {}).items():
        if (isinstance(binary, dict) and not binary.get('error') and not binary.get('debuggable')
                and not binary.get('split') and not binary.get('testOnly')
                and binary.get('signatureStatus') != 'invalid' and isinstance(binary.get('package'), str)):
            yield {'package': binary['package'], 'tag': (assets.get(str(key)) or (tag,))[0], 'binary': binary,
                   'asset': assets.get(str(key))}
    for entry in row.get('reviews') or []:
        if isinstance(entry, dict) and isinstance(entry.get('package'), str):
            yield {'package': entry['package'], 'tag': str(entry.get('releaseTag') or tag), 'binary': {}, 'asset': None}


def _apk(repo, tag, asset, binary, counts=None):
    """Download description for a release asset; never claims a verified signature that was not checked."""
    if not asset or not safe_tag(tag):
        return {}
    _, name, size, _ = asset
    if (not isinstance(name, str) or not ASSET.fullmatch(name) or REJECT.search(name) or BETA.search(name)
            or BETA.search(tag) or type(size) is not int or not 0 < size <= 350 * 1024 ** 2):
        return {}
    url = f'https://github.com/{repo}/releases/download/{tag}/{name}'
    if not exact_github(url, repo, 'releases/download/' + tag + '/' + name):
        return {}
    apk = {'name': name, 'size': size, 'download': url}
    if isinstance(counts, dict) and type(counts.get(f'{tag}/{name}')) is int and counts[f'{tag}/{name}'] >= 0:
        apk['downloadCount'] = counts[f'{tag}/{name}']
    if isinstance(binary.get('sha256'), str) and re.fullmatch('[0-9a-f]{64}', binary['sha256']):
        apk['sha256'] = binary['sha256']
    certs = verified_signers(binary)
    if certs:
        apk.update(signatureStatus='verified', signerSha256Set=list(certs))
    copy_manifest_fields(apk, binary)
    return apk


def _display(row, package, tag):
    """Fastlane / store-file / README fields saved for this release, if still current."""
    saved = (row.get('displayRefresh') or {}).get(package) or {}
    try:
        import bot
        if saved.get('key') != bot.display_key(row, tag):
            return {}
    except (ImportError, KeyError, TypeError, AttributeError):
        return {}
    fields = saved.get('fields') or {}
    out = {}
    for key, limit in (('name', 100), ('shortDescription', 280), ('longDescription', 6000), ('category', 100)):
        if isinstance(fields.get(key), str) and fields[key].strip():
            out[key] = fields[key][:limit]
    for key in ('icon', 'banner'):
        if art := web_art(fields.get(key)):
            out[key] = art
    if isinstance(fields.get('screenshots'), list):
        shots = [v for x in fields['screenshots'][:12] if (v := web_art(x))]
        if shots:
            out['screenshots'] = shots
    return out


def _display(row, package, tag):
    """Fastlane / store-file / README fields saved for this release, if still current."""
    saved = (row.get('displayRefresh') or {}).get(package) or {}
    try:
        import bot
        if saved.get('key') != bot.display_key(row, tag):
            return {}
    except (ImportError, KeyError, TypeError, AttributeError):
        return {}
    fields = saved.get('fields') or {}
    out = {}
    for key, limit in (('name', 100), ('shortDescription', 280), ('longDescription', 6000), ('category', 100)):
        if isinstance(fields.get(key), str) and fields[key].strip():
            out[key] = fields[key][:limit]
    for key in ('icon', 'banner'):
        if art := web_art(fields.get(key)):
            out[key] = art
    if isinstance(fields.get('screenshots'), list):
        shots = [v for x in fields['screenshots'][:12] if (v := web_art(x))]
        if shots:
            out['screenshots'] = shots
    return out


def unconfirmed(repos, published_packages, published_repos):
    """Topic-tagged repositories with a release APK whose Shizuku dependency could not be confirmed.

    They are shown with their data and the release download, clearly marked as unconfirmed.
    """
    out = {}
    for row in repos:
        info = row.get('repo') or {}
        name = str(info.get('name', ''))
        topics = [str(t).casefold() for t in info.get('topics') or []]
        if ('shizuku' not in topics or not SLUG.match(name) or row.get('apps')
                or name.casefold() in published_repos):
            continue
        icons = {}
        for c in _candidates(row):
            if icon := embedded_icon(c['binary'].get('embeddedIcon')):
                icons.setdefault(c['package'], icon)
        for c in _candidates(row):
            package, tag, binary = c['package'], c['tag'], c['binary']
            if not PACKAGE.match(package) or package in published_packages or package in out:
                continue
            stars = info.get('githubStars')
            item = {'package': package, 'repository': name, 'name': name.split('/')[1].replace('-', ' ').replace('_', ' '),
                    'shortDescription': _text(info.get('description'), 280),
                    'githubStars': stars if isinstance(stars, int) and stars >= 0 else 0,
                    'license': _text(info.get('license'), 60), 'shizukuRole': 'unclassified',
                    'sourceType': 'source_unverified', 'unconfirmed': True, 'pendingReview': True}
            if (row.get('priceHint') or {}).get('value') in ('free', 'iap', 'paid'):
                item['detectedPrice'] = row['priceHint']['value']
            if TAG.match(tag):
                item.update(releaseTag=tag, version=tag, releaseUrl=f'https://github.com/{name}/releases/tag/{tag}')
            if isinstance(binary.get('versionName'), str) and binary['versionName'].strip():
                item['versionName'] = binary['versionName'][:100]
            if type(binary.get('versionCode')) in (int, str):
                item['versionCode'] = binary['versionCode']
            if c['asset'] and isinstance(c['asset'][3], str):
                item['publishedAt'] = c['asset'][3][:40]
            if apk := _apk(name, tag, c['asset'], binary, row.get('assetDownloads')):
                item['apk'] = apk
            if not identity_matches(package, name):
                item['identityMismatch'] = True
            if icons.get(package):
                item['embeddedIcon'] = icons[package]
            item.update(_display(row, package, tag))
            out[package] = item
            break
    return sorted(out.values(), key=lambda r: (-r['githubStars'], r['repository'].casefold()))


def identity_matches(package, repository):
    """False when the APK's package shares no word with the repository name (a hint, e.g. a repo that hosts another app)."""
    repo = re.sub(r'[^a-z0-9]', '', repository.split('/')[-1].casefold())
    whole = re.sub(r'[^a-z0-9]', '', package.casefold())
    if len(repo) < 3 or repo in whole:
        return True
    return any(len(seg) >= 4 and seg in repo for seg in re.split(r'[^a-z0-9]+', package.casefold()))


def _text(value, limit):
    return ' '.join(value.split())[:limit] if isinstance(value, str) else ''


def build(state, apps):
    published = {str(a.get('repository', '')).casefold() for a in apps}
    repos = [r for r in (state.get('repos') or {}).values() if isinstance(r, dict)]
    known = {str((r.get('repo') or {}).get('name', '')).casefold() for r in repos if r.get('state')}
    queue, seen = [], set()
    for slug in (state.get('githubDocs') or {}).get('queue') or []:
        key = str(slug).casefold()
        if not SLUG.match(str(slug)) or key in published or key in known or key in seen:
            continue
        seen.add(key)
        queue.append({'package': 'repo:' + key, 'repository': slug, 'name': slug.split('/')[1]})
    no_apk = []
    for row in repos:
        info = row.get('repo') or {}
        name = str(info.get('name', ''))
        topics = [str(t).casefold() for t in info.get('topics') or []]
        if (row.get('state') != 'no_release_apk' or 'shizuku' not in topics or not SLUG.match(name)
                or name.casefold() in published):
            continue
        stars = info.get('githubStars')
        no_apk.append({'package': 'repo:' + name.casefold(), 'repository': name, 'name': name.split('/')[1],
                       'shortDescription': _text(info.get('description'), 280),
                       'githubStars': stars if isinstance(stars, int) and stars >= 0 else 0,
                       'license': _text(info.get('license'), 60)})
    no_apk.sort(key=lambda r: (-r['githubStars'], r['repository'].casefold()))
    queue.sort(key=lambda r: r['repository'].casefold())
    packages = {str(a.get('package', '')) for a in apps}
    hidden = unconfirmed(repos, packages, published) if SHOW_UNCONFIRMED else []
    if SHOW_UNCONFIRMED and (state.get('gitlab') or {}).get('results'):
        import gitlab_sync
        taken = packages | {r['package'] for r in hidden}
        hidden = hidden + gitlab_sync.unconfirmed(state['gitlab'], taken)
    return {'queueApps': queue[:LIMIT] if SHOW_QUEUE else [], 'noApkApps': no_apk[:LIMIT] if SHOW_NO_APK else [],
            'unconfirmedApps': hidden[:LIMIT]}


def augment(html, lists, hints=None):
    match = PAYLOAD.search(html)
    if not match or not match[2].strip():
        return html
    data = json.loads(match[2])
    pending = {str(a.get('package')) for a in data.get('apps') or [] if isinstance(a, dict)}
    lists = dict(lists, unconfirmedApps=[a for a in lists.get('unconfirmedApps', []) if a['package'] not in pending])
    data.update(lists)
    for group in ('apps', 'betaApps'):
        for a in data.get(group) or []:
            if isinstance(a, dict) and not a.get('detectedPrice') and (hints or {}).get(a.get('repository')) in ('free', 'iap', 'paid'):
                a['detectedPrice'] = hints[a['repository']]
    safe = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    return html[:match.start(2)] + safe + html[match.end(2):]


def augment_files(public, state, apps):
    lists = build(state, apps)
    hints = {(r.get('repo') or {}).get('name'): (r.get('priceHint') or {}).get('value')
             for r in (state.get('repos') or {}).values()}
    for name in ('index.html', 'details.html'):
        path = Path(public) / name
        if path.is_file():
            path.write_text(augment(path.read_text(encoding='utf-8'), lists, hints), encoding='utf-8')
    return {k: len(v) for k, v in lists.items()}
