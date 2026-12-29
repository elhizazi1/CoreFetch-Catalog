"""Preview scan of Shizuku apps hosted on GitLab.

Read only: it never writes to the catalog or to the checkpoint. It lists public GitLab projects that
look related to Shizuku, downloads the stable release APK of each, and runs the same APK analysis
and role classification that GitHub releases go through. The result is a report for a person to read.
Optional COREFETCH_GITLAB_TOKEN (read_api scope) raises GitLab's rate limit.
"""
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = 'https://gitlab.com/api/v4'
HOST = 'gitlab.com'
TOPICS = ('shizuku', 'shizuku-api', 'rikka-shizuku')
SEARCH = ('shizuku',)
SPAM = re.compile(r'deletion_scheduled|(?:^|/)ecoscan', re.I)
EXPERIMENTAL = re.compile(r'(?:^|[-_.+])(?:alpha\d*|beta\d*|rc\d*|preview\d*|dev\d*|nightly|snapshot|debug)(?:[-_.+]|$)', re.I)
APK_SIZE_LIMIT = 350 * 1024 ** 2
MAX_PROJECTS = 120
MAX_DOWNLOADS = 40


def trusted_url(url):
    """Only plain https links on gitlab.com, without credentials or odd characters."""
    if not isinstance(url, str) or any(ord(c) < 33 or c == '\\' for c in url):
        return False
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    return (parts.scheme == 'https' and (parts.hostname or '').lower() == HOST and not parts.username
            and not parts.password and parts.port in (None, 443))


def is_spam(path):
    return bool(SPAM.search(path or ''))


def apk_links(release, debug_pattern=None):
    """APK links attached to a release, best candidate first."""
    if not isinstance(release, dict) or release.get('upcoming_release'):
        return []
    if EXPERIMENTAL.search(str(release.get('tag_name') or '')):
        return []
    found = []
    links = (release.get('assets') or {}).get('links') or []
    for item in links if isinstance(links, list) else ():
        if not isinstance(item, dict):
            continue
        name = str(item.get('name') or '')
        url = item.get('direct_asset_url') or item.get('url')
        if not (name.lower().endswith('.apk') or str(url).lower().split('?')[0].endswith('.apk')):
            continue
        if debug_pattern and debug_pattern.search(name):
            continue
        if trusted_url(url):
            found.append({'name': name or Path(urllib.parse.urlsplit(url).path).name, 'url': url})
    found.sort(key=lambda a: (not re.search('universal|release', a['name'], re.I), a['name']))
    return found


class SameHostOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not trusted_url(newurl):
            raise urllib.error.URLError('Redirect left gitlab.com')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Client:
    def __init__(self, token=None, deadline=None):
        self.token = token
        self.deadline = deadline or time.time() + 900
        self.opener = urllib.request.build_opener(SameHostOnly())

    def _request(self, url):
        request = urllib.request.Request(url, headers={'User-Agent': 'CoreFetch-gitlab-preview'})
        if self.token:
            request.add_header('PRIVATE-TOKEN', self.token)
        return request

    def get(self, path):
        for attempt in range(3):
            if time.time() > self.deadline:
                return None
            try:
                with self.opener.open(self._request(API + path), timeout=25) as response:
                    return json.load(response)
            except urllib.error.HTTPError as error:
                if error.code == 429 and attempt < 2:
                    time.sleep(min(int(error.headers.get('Retry-After', '5') or 5), 10))
                    continue
                if error.code >= 500 and attempt < 2:
                    time.sleep(2)
                    continue
                return None
            except (urllib.error.URLError, TimeoutError, OSError, ValueError):
                if attempt < 2:
                    time.sleep(2)
                    continue
                return None
        return None

    def download(self, url, destination, limit=APK_SIZE_LIMIT):
        if not trusted_url(url):
            raise ValueError('Untrusted download link')
        digest = hashlib.sha256()
        size = 0
        with self.opener.open(self._request(url), timeout=60) as response, open(destination, 'wb') as out:
            while chunk := response.read(1024 * 256):
                size += len(chunk)
                if size > limit:
                    raise ValueError('APK is larger than the safety limit')
                digest.update(chunk)
                out.write(chunk)
        if not size:
            raise ValueError('Empty download')
        return digest.hexdigest()


def candidates(client):
    seen = {}

    def collect(query, via):
        for page in range(1, 4):
            rows = client.get(f'/projects?{query}&per_page=100&page={page}&simple=true&visibility=public&archived=false') or []
            for p in rows:
                if not is_spam(p.get('path_with_namespace')):
                    seen.setdefault(p['id'], dict(p, via=via))
            if len(rows) < 100:
                break
    for topic in TOPICS:
        collect('topic=' + urllib.parse.quote(topic), 'topic:' + topic)
    for text in SEARCH:
        collect('search=' + urllib.parse.quote(text), 'search:' + text)
    ordered = sorted(seen.values(), key=lambda p: (not p['via'].startswith('topic'), -(p.get('star_count') or 0)))
    return ordered[:MAX_PROJECTS]


def analyse(client, project, release, link):
    import bot  # the same analyzer and role rules as GitHub releases
    from apk_signatures import verify_signers, signing_fields
    row = {'project': project['path_with_namespace'], 'name': project.get('name'), 'description': project.get('description'),
           'released': release.get('released_at'), 'projectId': project['id'], 'stars': project.get('star_count', 0),
           'tag': release.get('tag_name'), 'asset': link['name'], 'url': link['url']}
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'app.apk'
        row['sha256'] = client.download(link['url'], path)
        verified = verify_signers(path)
        if verified['status'] == 'invalid':
            raise ValueError('APK signature verification failed')
        binary = bot.inspect('apk', path)
        binary['size'] = path.stat().st_size
        binary.update(signing_fields(verified))
    row.update(package=binary.get('package'), versionName=binary.get('versionName'),
               signature=binary.get('signatureStatus'), manifest=binary.get('manifest'),
               versionCode=binary.get('versionCode'), signers=binary.get('signerSha256Set') or [],
               sdk={k: binary[k] for k in ('minSdkVersion', 'targetSdkVersion') if isinstance(binary.get(k), int)},
               permissions=binary.get('manifestPermissions') or [], size=binary.get('size') or None,
               calls=sorted(binary.get('calls') or [])[:12], dexComplete=binary.get('dexComplete'),
               debuggable=binary.get('debuggable'), split=binary.get('split'), testOnly=binary.get('testOnly'),
               changelog=str(release.get('description') or '')[:6000])
    role, evidence = bot.role({'modules': {}}, binary, {})
    row['role'] = role
    row['roleBasis'] = evidence.get('roleBasis') if isinstance(evidence, dict) else None
    return row


def scan(client):
    import bot
    rows, skipped, downloads = [], [], 0
    for project in candidates(client):
        if time.time() > client.deadline or downloads >= MAX_DOWNLOADS:
            skipped.append(project['path_with_namespace'])
            continue
        releases = client.get(f"/projects/{project['id']}/releases?per_page=5") or []
        picked = next(((r, links[0]) for r in releases if (links := apk_links(r, bot.DEBUG))), None)
        if not picked:
            continue
        downloads += 1
        try:
            rows.append(analyse(client, project, *picked))
        except (OSError, ValueError, KeyError, urllib.error.URLError) as error:
            rows.append({'project': project['path_with_namespace'], 'tag': picked[0].get('tag_name'),
                         'error': f'{type(error).__name__}: {str(error)[:120]}'})
    return rows, skipped


def report(rows, skipped):
    ok = [r for r in rows if 'error' not in r]
    listed = [r for r in ok if r.get('role') in ('mandatory', 'optional', 'secondary')]
    lines = ['# GitLab preview scan', '',
             f'- Projects with a stable APK release: **{len(rows)}**',
             f'- Would be listed (Shizuku role found in the APK): **{len(listed)}**',
             f'- Held for review / no Shizuku signal: **{len(ok) - len(listed)}**',
             f'- Failed: **{len(rows) - len(ok)}** · Not reached (time or download limit): **{len(skipped)}**', '',
             '| Project | Tag | Package | Role | Signature |', '| --- | --- | --- | --- | --- |']
    for r in rows:
        if 'error' in r:
            lines.append(f"| {r['project']} | {r.get('tag') or '-'} | - | error: {r['error']} | - |")
        else:
            lines.append(f"| {r['project']} | {r['tag']} | {r.get('package') or '-'} | {r.get('role') or '-'} | {r.get('signature') or '-'} |")
    return '\n'.join(lines) + '\n'


def main():
    client = Client(os.environ.get('COREFETCH_GITLAB_TOKEN'))
    rows, skipped = scan(client)
    text = report(rows, skipped)
    print(text)
    Path('gitlab-preview.json').write_text(json.dumps({'rows': rows, 'notReached': skipped}, ensure_ascii=False, indent=1),
                                           encoding='utf-8')
    if summary := os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(summary, 'a', encoding='utf-8') as handle:
            handle.write(text)


if __name__ == '__main__':
    sys.exit(main())
