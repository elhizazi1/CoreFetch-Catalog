"""Keep a reviewed source preference without reintroducing the retired listing."""
import copy
import json
from pathlib import Path
import re
from apk_signatures import verified_signers
import gitlab_sync

REGISTRY = Path(__file__).resolve().parent / 'ops' / 'approved_source_migrations.json'
DISPLAY_FIELDS = frozenset(('name', 'shortDescription', 'longDescription', 'category',
    'sourceType', 'license', 'icon', 'banner', 'screenshots', 'publisherMetadataMatched',
    'publisherDetails', 'developerProfile', 'topics', 'embeddedIcon', 'reproducibleDeclared'))


def cases():
    return json.loads(REGISTRY.read_text()) if REGISTRY.is_file() else {}


def approved_migration(case_id):
    value = cases().get(case_id)
    if not isinstance(value, dict) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,79}', case_id):
        raise ValueError('Source migration is not approved')
    return value


def active(state):
    registry = cases()
    result = {}
    for package, entry in (state.get('sourceMigrations') or {}).items():
        if not isinstance(entry, dict):
            continue
        case = registry.get(entry.get('case'))
        if isinstance(case, dict) and case.get('package') == package:
            result[package] = (case, entry)
    return result


def usable_result(case, item):
    if not isinstance(item, dict) or not gitlab_sync.usable(item):
        return False
    try:
        return (item.get('project') == case['gitlab_project']
                and item.get('projectId') == case['gitlab_project_id']
                and item.get('package') == case['package']
                and item.get('asset') == case['asset']
                and item.get('signature') == 'verified'
                and tuple(sorted(set(item.get('signers', [])))) == tuple(sorted(case['signers']))
                and item.get('debuggable') is False and item.get('split') is False and item.get('testOnly') is False
                and item.get('dexComplete') is True
                and type(item.get('size')) is int and 0 < item['size'] <= gitlab_sync.scan.APK_SIZE_LIMIT
                and ('ShizukuProvider' in (item.get('manifest') or []) or 'Shizuku legacy permission' in (item.get('manifest') or []))
                and int(item.get('versionCode')) >= int(case['version_code'])
                and not gitlab_sync.scan.EXPERIMENTAL.search(item.get('tag', ''))
                and re.fullmatch(r'[0-9a-f]{64}', item.get('sha256') or ''))
    except (TypeError, ValueError):
        return False


def verified_variants(case, item):
    """Expose only additional APKs verified for this exact release and signer."""
    names = {v['asset'] for v in case.get('variants', [])}
    out = {}
    for v in item.get('verifiedVariants', []):
        if not isinstance(v, dict) or v.get('asset') not in names:
            continue
        if (v.get('project') != item.get('project') or v.get('projectId') != item.get('projectId')
                or v.get('package') != item.get('package') or v.get('tag') != item.get('tag')
                or str(v.get('versionCode')) != str(item.get('versionCode'))
                or v.get('versionName') != item.get('versionName') or v.get('signature') != 'verified'
                or tuple(sorted(set(v.get('signers', [])))) != tuple(sorted(case['signers']))
                or v.get('debuggable') is not False or v.get('split') is not False or v.get('testOnly') is not False
                or type(v.get('size')) is not int or v['size'] <= 0
                or not gitlab_sync.scan.trusted_url(v.get('url'))
                or not re.fullmatch(r'[0-9a-f]{64}', v.get('sha256') or '')):
            continue
        out[v['asset']] = {**gitlab_sync._apk(v), 'versionCode': v['versionCode'], 'versionName': v['versionName']}
    return list(out.values())


def preferred_rows(state):
    out = []
    for package, (case, entry) in active(state).items():
        results = (state.get('gitlab') or {}).get('results') or {}
        item = results.get(case['gitlab_project'])
        # Prefer the newest verified result from the reviewed source. If the
        # upstream is temporarily inaccessible, keep the original verified entry.
        if not usable_result(case, item):
            item = entry.get('lastGood')
        if not usable_result(case, item):
            continue
        # This is a reviewed source and package with the same verified signer.
        row = gitlab_sync.catalog_row({**item, 'humanRole': case['role']})
        if row is None:
            continue
        display = {k: v for k, v in (entry.get('display') or {}).items() if k in DISPLAY_FIELDS}
        row.update(copy.deepcopy(display))
        row['variants'] = verified_variants(case, item)
        if isinstance(item.get('changelog'), str) and item['changelog'].strip():
            row['changelog'] = item['changelog'][:6000]
        if verified_signers(row.get('apk')) != tuple(sorted(case['signers'])):
            continue
        out.append(row)
    return out


def community_entries(state):
    return [{'ref': case['gitlab_project'], 'kind': 'gitlab', 'role': case['role'], 'preferred_asset': case['asset'],
             'preferred_variants': [v['asset'] for v in case.get('variants', [])]}
            for case, _ in active(state).values()]
