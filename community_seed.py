"""Pull owner-approved public suggestions into the normal CoreFetch scanner."""
import re
from urllib.parse import urlencode

QUEUE = 'elhizazi1/CoreFetch-Community'
ROLE_WORDS = r'(?:mandatory|required|optional|secondary)'
SOURCE_URL = (
    r'https://(?:github\.com/([a-z0-9][a-z0-9-]{0,38}/[a-z0-9_.-]{1,100})'
    r'|gitlab\.com/([a-z0-9_.-]{1,100}(?:/[a-z0-9_.-]{1,100}){1,4})'
    r'|(?:www\.)?f-droid\.org/(?:[a-z]{2,3}(?:-[a-z]{2,4})?/)?packages/([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+)'
    r'|apt\.izzysoft\.de/fdroid/index/apk/([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+)'
    r'|play\.google\.com/store/apps/details\?id=([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+)(?:&[a-z]{2,3}=[a-z0-9_-]+)*)'
)
KINDS = ('github', 'gitlab', 'fdroid', 'izzy', 'play')
APPROVE = re.compile(
    r'/approve[ \t]+' + SOURCE_URL + r'/?'
    r'(?:[ \t]+(?:/?role[ \t]+)?(' + ROLE_WORDS + '))?',
    re.I,
)


def parse_source(value):
    """('github'|'gitlab'|'fdroid'|'izzy'|'play', reference) for a supported link, else None."""
    match = re.fullmatch(SOURCE_URL + r'/?', (value or '').strip(), re.I)
    return _source(match)


def _source(match):
    if not match:
        return None
    for kind, ref in zip(KINDS, match.groups()):
        if ref:
            if kind in ('github', 'gitlab') and any(part in {'.', '..'} for part in ref.split('/')):
                return None
            return kind, (ref if kind in ('github', 'gitlab') else ref)
    return None


ROLE = re.compile(r'/role[ \t]+(mandatory|required|optional|secondary)', re.I)
ROLES = {'mandatory': 'mandatory', 'required': 'mandatory', 'optional': 'optional', 'secondary': 'secondary'}


def declared_role(comment, owner_id):
    """Dependency role set by the owner with `/role X` or at the end of `/approve URL [role] X`."""
    if comment.get('user', {}).get('id') != owner_id:
        return None
    body = (comment.get('body') or '').strip()
    match = ROLE.fullmatch(body)
    if match:
        return ROLES[match[1].lower()]
    match = APPROVE.fullmatch(body)
    if match and match.group(len(KINDS) + 1):
        return ROLES[match.group(len(KINDS) + 1).lower()]
    return None


def approved_source(comment, owner_id):
    """(kind, reference) approved by the repository owner in this comment."""
    if comment.get('user', {}).get('id') != owner_id:
        return None
    return _source(APPROVE.fullmatch((comment.get('body') or '').strip()))


def approved_repo(comment, owner_id):
    """GitHub repository approved by the owner (kept for the existing GitHub flow)."""
    found = approved_source(comment, owner_id)
    return found[1] if found and found[0] == 'github' else None


def pull(api, state, register, *, limit=10):
    details, _ = api.get('/repos/' + QUEUE)
    if not details or details.get('private') or details.get('full_name', '').casefold() != QUEUE.casefold():
        return 0
    owner_id = details['owner']['id']
    imported = state.setdefault('communityImported', {})
    total = 0
    for page in range(1, 11):
        query = urlencode({'state': 'open', 'labels': 'catalog-approved',
                           'sort': 'created', 'direction': 'desc', 'per_page': 100, 'page': page})
        issues, _ = api.get(f'/repos/{QUEUE}/issues?' + query)
        if not issues:
            break
        for issue in issues:
            if 'pull_request' in issue:
                continue
            done = imported.get(str(issue['number']))
            if done and done.get('updatedAt') == issue.get('updated_at'):
                continue
            if not any(i.get('name') == 'catalog-approved' for i in issue.get('labels', [])):
                continue
            thread = []
            for cp in range(1, 6):
                comments, _ = api.get(
                    f'/repos/{QUEUE}/issues/{issue["number"]}/comments?per_page=100&page={cp}')
                thread.extend(comments or [])
                if len(comments or []) < 100:
                    break
            match = next(((c, found) for c in reversed(thread)
                          if (found := approved_source(c, owner_id))), None)
            if not match:
                continue
            comment, (kind, name) = match
            human_role = next((r for c in reversed(thread) if (r := declared_role(c, owner_id))), None)
            if kind != 'github':
                title = str(issue.get('title') or '')
                state.setdefault('communitySources', {})[f'{kind}:{name.casefold()}'] = {
                    'kind': kind, 'ref': name, 'role': human_role, 'issue': issue['number'],
                    'name': re.sub(r'^\[App\]\s*', '', title).strip()[:80]}
                imported[str(issue['number'])] = {'source': f'{kind}:{name}', 'approvalId': comment['id'],
                                                  'role': human_role, 'updatedAt': issue.get('updated_at')}
                total += 1
                continue
            if done and done.get('approvalId') == comment['id'] and done.get('role') == human_role:
                done['updatedAt'] = issue.get('updated_at')
                continue
            repo, _ = api.get('/repos/' + name)
            if (not repo or repo.get('private') or repo.get('archived')
                    or repo.get('full_name', '').casefold() != name.casefold()):
                continue
            register(state, repo)
            row = state['repos'].get(str(repo['id']))
            if row is None:
                continue
            row['last'] = 0
            row.pop('etag', None)
            row.pop('docDiscoveryOnly', None)
            if human_role:
                row['submission'] = {
                    'role': human_role, 'communityApproved': 'yes',
                    'evidence': f'Owner-reviewed in community issue #{issue["number"]}: the dependency type was verified by a person.'}
            imported[str(issue['number'])] = {'repositoryId': repo['id'], 'approvalId': comment['id'],
                                              'role': human_role, 'updatedAt': issue.get('updated_at')}
            total += 1
            if total >= limit:
                return total
        if len(issues) < 100:
            break
    return total


def main():
    import bot
    existing = bot.seeds

    def seeds(api, state):
        existing(api, state)
        try:
            added = pull(api, state, bot.register)
        except (OSError, ValueError, KeyError, TypeError, bot.Stop) as exc:
            print(f'Community queue unavailable ({type(exc).__name__}); continuing the standard scan.')
        else:
            print(f'Community repositories queued: {added}')

    bot.seeds = seeds
    bot.main()


if __name__ == '__main__':
    main()
