#!/usr/bin/env python
"""Per-batch quality metrics, so a review pass can target the weak batches.

  python batchreport.py <units.json> <tr dir with bNNN.json>
"""
import sys, os, json, glob, re

TOKEN = re.compile(r'\{([^{}]*)\}')
FREE = {'n', 'page'}


def tags(s):
    return [t for t in TOKEN.findall(s) if t not in FREE]


def main(units_path, batchdir):
    units = json.load(open(units_path, encoding='utf-8'))
    rows = []
    for f in sorted(glob.glob(os.path.join(batchdir, 'b*.json'))):
        try:
            tr = json.load(open(f, encoding='utf-8'))
        except Exception:
            rows.append((os.path.basename(f), -1, 0, 0, 0, 0, 0))
            continue
        nonascii = tdrift = longline = short = 0
        total = 0
        for k, v in tr.items():
            if k not in units:
                continue
            src = units[k]['t'] if isinstance(units[k], dict) else units[k]
            total += 1
            if any(ord(c) > 126 for c in v):
                nonascii += 1
            if tags(src) != tags(v):
                tdrift += 1
            plain_src = len(TOKEN.sub('', src))
            plain_en = len(TOKEN.sub('', v))
            if plain_src > 25 and plain_en < plain_src * 0.4:
                short += 1
            for line in v.split('{n}'):
                if len(TOKEN.sub('', line)) > 60:
                    longline += 1
                    break
        rows.append((os.path.basename(f), total, nonascii, tdrift, short, longline, 0))
    rows.sort(key=lambda r: -(r[2] * 3 + r[3] + r[4] + r[5]))
    print('%-10s %5s %8s %6s %6s %7s' % ('batch', 'units', 'nonASCII', 'tagDrift', 'short', 'longLine'))
    for r in rows[:25]:
        print('%-10s %5d %8d %6d %6d %7d' % r[:6])
    ok = sum(1 for r in rows if r[2] == 0 and r[3] == 0 and r[4] == 0 and r[5] == 0)
    print('%d clean batches of %d' % (ok, len(rows)))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
