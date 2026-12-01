#!/usr/bin/env python
"""Scan a built image for leftover Japanese (SJIS) text.

  python leftovers.py <hdi> [--min 3] [--top 25]

Walks every file in the image, decodes the containers the patcher uses, and reports the
files that still contain runs of double-byte Japanese characters.
"""
import os, sys, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hdi, gmt_container as G

PREFIXES = ('FC', 'CA', 'MS', 'ID', 'ET', 'M', 'P')


def sjis_runs(buf, minlen=3):
    """-> list of decoded strings that are >= minlen Japanese chars"""
    out = []
    i = 0
    n = len(buf)
    while i < n - 1:
        c = buf[i]
        if 0x81 <= c <= 0x9F or 0xE0 <= c <= 0xEF:
            start = i
            chars = 0
            while i + 1 < n:
                c = buf[i]
                if 0x81 <= c <= 0x9F or 0xE0 <= c <= 0xEF:
                    i += 2
                    chars += 1
                elif 0x20 <= c <= 0x7E or c in (0x0A, 0x00):
                    break
                else:
                    break
            if chars >= minlen:
                try:
                    out.append(buf[start:i].decode('cp932'))
                except UnicodeDecodeError:
                    pass
        else:
            i += 1
    return out


def walk(h, prefix, acc):
    for name, attr, size in h.listdir(prefix):
        p = (prefix + '\\' + name) if prefix else name
        if attr & 0x10:
            walk(h, p, acc)
        else:
            acc.append(p)


def guess_prefix(path):
    stem = os.path.basename(path).upper().rsplit('.', 1)[0]
    for pre in PREFIXES:
        if stem.startswith(pre):
            rest = stem[len(pre):]
            if len(rest) in (3, 4) and all(c in '0123456789ABCDEF' for c in rest):
                return pre, int(rest, 16)
    return None, None


def main(img, minlen=3, top=25):
    h = hdi.Fat12(img)
    files = []
    walk(h, '', files)
    report = []
    for f in files:
        try:
            data = h.read(f)
        except Exception:
            continue
        pre, fid = guess_prefix(f)
        chunks = [data]
        if pre:
            try:
                chunks = G.decode(data, pre, fid)
            except Exception:
                chunks = [data]
        total = []
        for c in chunks:
            total += sjis_runs(c, minlen)
        if total:
            report.append((len(total), f, total[:3]))
    report.sort(reverse=True)
    for cnt, f, sample in report[:top]:
        print('%5d  %-28s %s' % (cnt, f, ' | '.join(s.replace('\n', ' ')[:26] for s in sample)))
    print('%d files with Japanese text, %d runs total' %
          (len(report), sum(r[0] for r in report)))


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    main(args[0], int(args[1]) if len(args) > 1 else 3)
