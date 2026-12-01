#!/usr/bin/env python
"""Find menu entries whose translation is too long.

Menu entries are the text runs right after a `menu_add` (0x1b2) op.  The game draws them
one per line inside the small choice window; if an entry wraps, the highlighted selection
ends up on the wrong row.  English has to stay short there.

  python menucheck.py <DDS98 dir> <scripts.json> [--limit N]
"""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import msfile

MENU_ADD = 0x1b2
SAFE = 23


def main(D, tr_json, limit=60):
    tr = json.load(open(tr_json, encoding='utf-8'))
    long = []
    total = 0
    for path in msfile.script_files(D):
        stem = os.path.basename(path).rsplit('.', 1)[0].upper()
        if not any(k.startswith(stem + ':') for k in tr):
            continue
        pre, fid = msfile.parse_name(path)
        for ci, ch in enumerate(msfile.load(path, pre, fid)):
            for rec in msfile.parse_chunk(ch):
                try:
                    items, _ = msfile.items_of(rec)
                except (ValueError, AssertionError):
                    continue
                for i, it in enumerate(items):
                    if it[2] != 'op' or it[3][0] != MENU_ADD:
                        continue
                    if i + 1 >= len(items) or items[i + 1][2] != 'text':
                        continue
                    off = items[i + 1][0]
                    key = '%s:c%02x:r%02x:%04x' % (stem, ci, rec.rid, off)
                    if key not in tr:
                        continue
                    total += 1
                    v = tr[key]
                    v = v['t'] if isinstance(v, dict) else v
                    visible = len(msfile.TAG_RE.sub('', v)) if hasattr(msfile, 'TAG_RE') else len(v)
                    if visible > SAFE or '{n}' in v:
                        long.append((visible, key, v))
    long.sort(reverse=True)
    print('%d menu entries, %d too long or broken' % (total, len(long)))
    for v, k, t in long[:limit]:
        print('  %3d %-28s %s' % (v, k, t))
    return len(long)


def emit(D, tr_json, units_path, out_json, safe=23):
    """-> {key: {"jp": source, "en": current, "max": safe}} for every offender"""
    tr = json.load(open(tr_json, encoding='utf-8'))
    units = json.load(open(units_path, encoding='utf-8'))
    out = {}
    for path in msfile.script_files(D):
        stem = os.path.basename(path).rsplit('.', 1)[0].upper()
        if not any(k.startswith(stem + ':') for k in tr):
            continue
        pre, fid = msfile.parse_name(path)
        for ci, ch in enumerate(msfile.load(path, pre, fid)):
            for rec in msfile.parse_chunk(ch):
                try:
                    items, _ = msfile.items_of(rec)
                except (ValueError, AssertionError):
                    continue
                for i, it in enumerate(items):
                    if it[2] != 'op' or it[3][0] != MENU_ADD:
                        continue
                    if i + 1 >= len(items) or items[i + 1][2] != 'text':
                        continue
                    key = '%s:c%02x:r%02x:%04x' % (stem, ci, rec.rid, items[i + 1][0])
                    if key not in tr:
                        continue
                    v = tr[key]
                    v = v['t'] if isinstance(v, dict) else v
                    visible = len(msfile.TAG_RE.sub('', v)) if hasattr(msfile, 'TAG_RE') else len(v)
                    if visible > safe or '{n}' in v:
                        u = units.get(key)
                        u = (u['t'] if isinstance(u, dict) else u) if u else ''
                        out[key] = {'jp': u, 'en': v, 'max': safe, 'now': visible}
    json.dump(out, open(out_json, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
    print('emitted %d entries to %s' % (len(out), out_json))


if __name__ == '__main__':
    if sys.argv[1] == 'emit':
        emit(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])
    else:
        sys.exit(1 if main(sys.argv[1], sys.argv[2]) else 0)
