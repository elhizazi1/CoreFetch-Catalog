"""Read display metadata at an exact public source commit without downloading APKs."""
from pathlib import Path
import re
import tempfile

from bot import add_display_fallbacks, fastlane_archive_text, inspect, metadata
from fast_release import DISPLAY_FIELDS, DISPLAY_PRIORITY, display_patch
from publisher_display import known_publisher, merge_publisher_details, project_publisher_details

COMMIT = re.compile(r'[a-f0-9]{40}\Z')


def refresh_metadata(api, state, slug, sha):
    if not COMMIT.fullmatch(sha):
        raise ValueError('Invalid metadata commit')
    matches = [row for row in state['repos'].values()
               if row.get('repo', {}).get('name', '').casefold() == slug.casefold() and row.get('apps')]
    if len(matches) != 1:
        return 'not_indexed'
    row = matches[0]
    full_name = row['repo']['name']
    commits, _ = api.get('/repos/' + full_name + '/commits/' + sha)
    if not commits or commits.get('sha') != sha:
        return 'deferred_metadata'
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'source.zip'
        api.download('https://codeload.github.com/' + full_name + '/zip/' + sha, path, 160*1024**2)
        src = inspect('source', path)
        if src.get('error'):
            return 'deferred_metadata'
        texts = fastlane_archive_text(path, src.get('metadata_paths', []))
        if texts is None:
            return 'deferred_metadata'
        src['fastlane_text'] = texts
    updated = []
    localized_proof = {}
    pinned_repo = {**row['repo'], 'branch': sha, 'description': row['repo'].get('description', '')}
    for app in row['apps']:
        if app.get('repository', '').casefold() != slug.casefold():
            return 'deferred_metadata'
        # Pin both reads: never blend the queued version with a newer branch.
        docs, add, at, got, _ = metadata(api, pinned_repo, sha, app['package'], src, app.get('versionName'), app.get('versionCode'))
        add_display_fallbacks(api, pinned_repo, sha, src, add, at, got)
        labels = docs.get('sources', {})
        safe = {k: docs[k] for k in DISPLAY_FIELDS if labels.get(k) in DISPLAY_PRIORITY and k in docs}
        changes = display_patch(app, {**safe, 'sources': labels})
        revised = {**app, **changes, **({'sources': {
            **(app.get('sources') or {}), **{k: labels[k] for k in changes}
        }} if changes else {})}
        # metadata() accepts only a shizu_store.json entry with the exact
        # released package. Restore a historical match only when that exact
        # package is freshly observed at the reviewed commit.
        if known_publisher(row, app):
            observed = project_publisher_details(docs.get('publisherDetails'))
            if observed:
                localized_proof[app['package']] = observed
                revised['publisherDetails'] = merge_publisher_details(app.get('publisherDetails'), observed)
                revised['publisherMetadataMatched'] = True
        updated.append(revised)
    row['apps'] = updated
    key = slug.casefold()
    state.setdefault('metadataChecked', {})[key] = sha
    # Staging-only proof. The writer consumes it, but does not persist it
    # to the live state. It also allows recovery when private data already
    # contains the new description while the public projection is stale.
    state.setdefault('metadataPublisherProof', {})[key] = {'sha': sha, 'packages': localized_proof}
    return 'metadata_checked'
