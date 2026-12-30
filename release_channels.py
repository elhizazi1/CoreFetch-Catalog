"""Repository-scoped auxiliary distribution channels, approved by catalog maintainers.

These releases are distributed independently, so selecting them as the repository's
single standard/beta candidate could replace an unrelated Android package.
"""
import json
from functools import lru_cache
from pathlib import Path

REGISTRY = Path(__file__).resolve().parent / 'ops' / 'auxiliary_release_channels.json'


@lru_cache(maxsize=1)
def channel_registry():
    data = json.loads(REGISTRY.read_text(encoding='utf-8'))
    if data.get('schemaVersion') != 1 or not isinstance(data.get('repositories'), dict):
        raise ValueError('Invalid auxiliary release channel registry')
    result = {}
    for repo, rule in data['repositories'].items():
        prefixes = rule.get('tagPrefixes') if isinstance(rule, dict) else None
        if not isinstance(repo, str) or '/' not in repo or not isinstance(prefixes, list) or not prefixes:
            raise ValueError('Invalid auxiliary release channel rule')
        if any(not isinstance(p, str) or not p or p.strip() != p for p in prefixes):
            raise ValueError('Invalid auxiliary release tag prefix')
        result[repo.casefold()] = tuple(prefixes)
    return result


def catalog_releases(repo, releases):
    """Preserve original release order; never filter an unconfigured repository."""
    prefixes = channel_registry().get(repo.casefold(), ())
    if not isinstance(releases, list):
        return []
    return [release for release in releases
            if not (isinstance(release, dict) and isinstance(release.get('tag_name'), str)
                    and release['tag_name'].startswith(prefixes))]
