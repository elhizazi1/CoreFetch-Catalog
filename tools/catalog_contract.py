"""Describe a catalog.json (the app's contract) and compare two catalogs field by field.

  python3 catalog_contract.py describe catalog.json > contract.json
  python3 catalog_contract.py compare OLD.json NEW.json     # exit 1 on any breaking difference
"""
import collections
import json
import sys


def kind(value):
    return ('null' if value is None else 'bool' if isinstance(value, bool) else
            'int' if isinstance(value, int) else 'float' if isinstance(value, float) else
            'string' if isinstance(value, str) else 'list' if isinstance(value, list) else 'object')


def walk(value, path, stats, rows_seen):
    if isinstance(value, dict):
        for key, child in value.items():
            p = path + '.' + key
            stats[p]['types'][kind(child)] += 1
            if isinstance(child, str) and len(stats[p]['values']) < 12:
                stats[p]['values'].add(child[:40])
            walk(child, p, stats, rows_seen)
    elif isinstance(value, list):
        for child in value:
            p = path + '[]'
            stats[p]['types'][kind(child)] += 1
            walk(child, p, stats, rows_seen)


def describe(catalog):
    out = {'topLevel': {k: kind(v) for k, v in catalog.items()}, 'sections': {}}
    for section in ('apps', 'providers'):
        rows = catalog.get(section) or []
        stats = collections.defaultdict(lambda: {'types': collections.Counter(), 'values': set()})
        for row in rows:
            stats[section]['types']['object'] += 1
            walk(row, section, stats, None)
        fields = {}
        for path, s in sorted(stats.items()):
            total = sum(s['types'].values())
            fields[path] = {'types': dict(s['types']), 'present': total,
                            'sampleValues': sorted(s['values'])[:8] if len(s['values']) < 12 else 'many'}
        out['sections'][section] = {'rows': len(rows), 'fields': fields}
    return out


def compare(old, new):
    problems, notes = [], []
    if set(old) - set(new):
        problems.append('top-level keys missing: %s' % sorted(set(old) - set(new)))
    for key in set(old) & set(new):
        if key not in ('apps', 'providers') and kind(old[key]) != kind(new[key]):
            problems.append('top-level %s changed type' % key)
    for section, identity in (('apps', lambda r: (r.get('package'), r.get('distribution') or 'github')),
                              ('providers', lambda r: (r.get('package'), r.get('repository')))):
        a, b = old.get(section) or [], new.get(section) or []
        da, db = {identity(r): r for r in a}, {identity(r): r for r in b}
        if len(da) != len(a) or len(db) != len(b):
            problems.append('%s: duplicate identities' % section)
        gone = sorted(map(str, set(da) - set(db)))
        extra = sorted(map(str, set(db) - set(da)))
        if gone:
            problems.append('%s missing from new: %d e.g. %s' % (section, len(gone), gone[:5]))
        if extra:
            notes.append('%s only in new: %d' % (section, len(extra)))
        changed = collections.Counter()
        for key in set(da) & set(db):
            x, y = da[key], db[key]
            for field in set(x) | set(y):
                if field not in y:
                    problems.append('%s %s lost field %s' % (section, key, field))
                elif field in x and kind(x[field]) != kind(y[field]) and x[field] is not None and y[field] is not None:
                    problems.append('%s %s field %s type %s -> %s' % (section, key, field, kind(x[field]), kind(y[field])))
                elif field not in x:
                    changed['new field ' + field] += 1
                elif x[field] != y[field]:
                    changed['value differs: ' + field] += 1
        for text, count in changed.most_common(15):
            notes.append('%s: %s (%d rows)' % (section, text, count))
    return problems, notes


def load(path):
    with open(path, encoding='utf-8') as handle:
        return json.load(handle)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'describe':
        print(json.dumps(describe(load(sys.argv[2])), ensure_ascii=False, indent=1))
    elif len(sys.argv) == 4 and sys.argv[1] == 'compare':
        problems, notes = compare(load(sys.argv[2]), load(sys.argv[3]))
        for line in problems[:60]:
            print('BREAKING:', line)
        for line in notes:
            print('note:', line)
        print('RESULT:', 'FAIL (%d breaking)' % len(problems) if problems else 'PASS')
        sys.exit(1 if problems else 0)
    else:
        sys.exit(__doc__)
