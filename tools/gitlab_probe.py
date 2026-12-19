"""Read-only probe: how many Shizuku-related Android projects does GitLab host?

Prints a Markdown summary and writes gitlab-probe.json. It changes nothing in the catalog.
Optional COREFETCH_GITLAB_TOKEN (read_api) raises the rate limit.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

API = 'https://gitlab.com/api/v4'
TOPICS = ('shizuku', 'shizuku-api', 'rikka-shizuku')
SEARCH = ('shizuku',)
APK_HINTS = ('.apk',)
DEADLINE = time.time() + 420  # stop checking releases after 7 minutes
MAX_RELEASE_CHECKS = 400


RATE_LIMITED = []


def get(path):
    if time.time() > DEADLINE and '/releases' in path:
        return None
    request = urllib.request.Request(API + path, headers={'User-Agent': 'CoreFetch-probe'})
    token = os.environ.get('COREFETCH_GITLAB_TOKEN')
    if token:
        request.add_header('PRIVATE-TOKEN', token)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 429 and attempt < 2:
                RATE_LIMITED.append(path)
                time.sleep(min(int(error.headers.get('Retry-After', '5') or 5), 10))
                continue
            if error.code in (500, 502, 503, 504) and attempt < 2:
                time.sleep(2)
                continue
            return None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            if attempt < 2:
                time.sleep(2)
                continue
            return None
    return None


def projects(query):
    found, page = [], 1
    while page <= 5:
        rows = get(f'/projects?{query}&per_page=100&page={page}&simple=true&visibility=public&archived=false') or []
        found.extend(rows)
        if len(rows) < 100:
            break
        page += 1
    return found


def release_has_apk(project_id):
    rows = get(f'/projects/{project_id}/releases?per_page=3') or []
    for release in rows:
        links = (release.get('assets') or {}).get('links') or []
        sources = (release.get('assets') or {}).get('sources') or []
        names = [str(x.get('name', '')) + str(x.get('url', '')) for x in links + sources]
        if any(any(h in n.lower() for h in APK_HINTS) for n in names):
            return release.get('tag_name') or 'release'
    return ''


def main():
    seen = {}
    for topic in TOPICS:
        for p in projects('topic=' + urllib.parse.quote(topic)):
            seen.setdefault(p['id'], dict(p, via='topic:' + topic))
    for text in SEARCH:
        for p in projects('search=' + urllib.parse.quote(text)):
            seen.setdefault(p['id'], dict(p, via='search:' + text))
    print(f'Found {len(seen)} candidate projects; checking releases...', flush=True)
    ordered = sorted(seen.values(), key=lambda p: (not p['via'].startswith('topic'), p.get('last_activity_at') or ''), reverse=False)
    ordered = [p for p in ordered if p['via'].startswith('topic')] + sorted(
        [p for p in ordered if not p['via'].startswith('topic')], key=lambda p: p.get('last_activity_at') or '', reverse=True)
    checked = ordered[:MAX_RELEASE_CHECKS]

    def check(p):
        tag = release_has_apk(p['id']) if time.time() < DEADLINE else None
        return {'path': p['path_with_namespace'], 'via': p['via'], 'stars': p.get('star_count', 0),
                'lastActivity': (p.get('last_activity_at') or '')[:10], 'releaseWithApk': tag or '',
                'checked': tag is not None}
    rows = []
    with ThreadPoolExecutor(4) as pool:
        for done, row in enumerate(pool.map(check, checked), 1):
            rows.append(row)
            if done % 20 == 0:
                print(f'  checked {done}/{len(checked)} (rate-limited calls so far: {len(RATE_LIMITED)})', flush=True)
    skipped = len(ordered) - len(checked)
    rows.sort(key=lambda r: (not r['releaseWithApk'], -r['stars']))
    with_apk = [r for r in rows if r['releaseWithApk']]
    print(f'Rate-limited calls: {len(RATE_LIMITED)}', flush=True)
    unchecked = skipped + sum(1 for r in rows if not r['checked'])
    lines = [f'# GitLab probe', '', f'- Projects found: **{len(seen)}** (releases not checked for {unchecked}; rate-limited calls: {len(RATE_LIMITED)})',
             f'- With an APK attached to a release: **{len(with_apk)}**', '',
             '| Project | Found by | Stars | Last activity | Release with APK |', '| --- | --- | ---: | --- | --- |']
    lines += [f"| {r['path']} | {r['via']} | {r['stars']} | {r['lastActivity']} | {r['releaseWithApk'] or '-'} |"
              for r in rows[:150]]
    text = '\n'.join(lines) + '\n'
    print(text)
    with open('gitlab-probe.json', 'w', encoding='utf-8') as handle:
        json.dump(rows, handle, ensure_ascii=False, indent=1)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as handle:
            handle.write(text)


if __name__ == '__main__':
    sys.exit(main())
