"""Bounded, non-erasing publisher display metadata shared by scan and publish."""
import copy
import re
from urllib.parse import urlsplit

LOCALE = re.compile(r'(?:[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8}){0,3}|default)\Z')
TEXT_LIMITS = {'detailed_description': 6000, 'developer_message': 1000,
               'developer_name': 100, 'category': 100}
URL_FIELDS = ('banner_url', 'icon_url', 'app_website')
MAX_LOCALES = 23


def display_url(value):
    if not isinstance(value, str) or any(c.isspace() for c in value):
        return None
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None
    return value if (parsed.scheme == 'https' and parsed.hostname
                     and parsed.username is None and parsed.password is None) else None


def project_publisher_details(value):
    """Use the same limits and fields as the public catalog projection."""
    if not isinstance(value, dict):
        return {}
    out = {}
    for lang, item in list(value.items())[:MAX_LOCALES]:
        if not isinstance(lang, str) or not LOCALE.fullmatch(lang) or not isinstance(item, dict):
            continue
        clean = {k: item[k][:limit] for k, limit in TEXT_LIMITS.items()
                 if isinstance(item.get(k), str) and item[k].strip()}
        for k in URL_FIELDS:
            if url := display_url(item.get(k)):
                clean[k] = url
        if item.get('price') in ('free', 'iap', 'paid'):
            clean['price'] = item['price']
        if clean:
            out[lang] = clean
    return out


def merge_publisher_details(old, observed):
    """A missing language or field cannot erase a previously published value."""
    result = copy.deepcopy(old) if isinstance(old, dict) else {}
    for lang, values in project_publisher_details(observed).items():
        if lang not in result and len(result) >= MAX_LOCALES:
            continue
        base = result.get(lang)
        result[lang] = {**(base if isinstance(base, dict) else {}), **values}
    return result


def known_publisher(row, app):
    """Recognize a previously matched package even if a release scan lost its flag.

    A historical cache is only a provenance hint; the metadata scanner must
    separately observe an exact matching publisher entry at the dispatched
    source commit before using it.
    """
    if app.get('publisherMetadataMatched') is True:
        return True
    cached = row.get('publisherMetadata')
    repo = (row.get('repo') or {}).get('name', '')
    if not isinstance(cached, dict) or not isinstance(repo, str) or not repo:
        return False
    key = cached.get('key')
    packages = cached.get('packages')
    return (isinstance(key, list) and len(key) == 3 and isinstance(key[0], str)
            and key[0].casefold() == repo.casefold()
            and str(app.get('repository', '')).casefold() == repo.casefold()
            and isinstance(packages, list) and app.get('package') in packages)
