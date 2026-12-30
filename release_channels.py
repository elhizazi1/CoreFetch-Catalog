"""Repository-scoped auxiliary distribution channels, approved by catalog maintainers.

These releases are distributed independently, so selecting them as the repository's
single standard/beta candidate could replace an unrelated Android package.
"""
import json
import re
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

@lru_cache(maxsize=1)
def preview_registry():
    data = json.loads(REGISTRY.read_text(encoding='utf-8'))
    result = {}
    for repo, rule in data['repositories'].items():
        channels = rule.get('previewChannels', [])
        if not isinstance(channels, list) or len(channels) > 4:
            raise ValueError('Invalid auxiliary preview channels')
        by_prefix = {}
        for channel in channels:
            if not isinstance(channel, dict):
                raise ValueError('Invalid auxiliary preview channel')
            prefix, pkg, asset, name, cert = (channel.get(k) for k in
                ('tagPrefix','package','asset','name','signerSha256'))
            if (prefix not in channel_registry().get(repo.casefold(), ()) or prefix in by_prefix
                    or not isinstance(pkg,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+',pkg)
                    or not isinstance(asset,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._+()-]{0,174}\.apk',asset)
                    or not isinstance(name,str) or not 1<=len(name)<=100
                    or not isinstance(cert,str) or not re.fullmatch('[a-f0-9]{64}',cert)):
                raise ValueError('Invalid approved auxiliary preview identity')
            stable = channel.get('allowStable', False)
            metadata = channel.get('metadataPrefix')
            if type(stable) is not bool or (metadata is not None and (
                    not isinstance(metadata,str) or not re.fullmatch(
                        r'src/[A-Za-z0-9_-]+/fastlane/metadata/android/',metadata))):
                raise ValueError('Invalid auxiliary stable distribution configuration')
            if stable and not metadata:
                raise ValueError('Stable auxiliary distribution requires its own metadata path')
            by_prefix[prefix]=dict(channel)
        if len({c['package'] for c in by_prefix.values()})!=len(by_prefix):
            raise ValueError('Duplicate auxiliary preview package')
        if by_prefix:result[repo.casefold()]=by_prefix
    return result


def preview_channels(repo):
    return preview_registry().get(repo.casefold(), {})


def preview_limit():
    # Reserve bounded extra slots for explicitly configured auxiliary publishers
    # without crowding out the pre-existing 100 ordinary beta entries.
    return 100 + min(20, sum(1+len(rules) for rules in preview_registry().values()))


def stable_channel(repo, package):
    """An explicitly approved, independently identified auxiliary APK."""
    return next((rule for rule in preview_channels(repo).values()
                 if rule.get('allowStable') is True and rule['package']==package),None)
