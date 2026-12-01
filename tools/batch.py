#!/usr/bin/env python
"""Split translation units into batches and validate translated batches.

  python batch.py split  <units.json> <outdir> [size]
  python batch.py validate <units.json> <trdir> [prefix]

Batches are ordered by file and offset so each batch reads as one scene.
"""
import json, os, re, sys

TOKEN = re.compile(r'\{([^{}]*)\}')
FREE = {'n', 'page'}
LIMITS = {'ET0001:n': 20, 'ET0001:d': 52, 'ET0004:n': 16, 'ET0004:d': 40,
          'ET0010': 25, 'ET0101': 18, 'ET0000': 16, 'PN:': 15, 'EXE:': 60}


def limit_of(k):
    for pref, n in LIMITS.items():
        if k.startswith(pref):
            return n
    return 0


def split(units, outdir, size):
    os.makedirs(outdir, exist_ok=True)
    def sortkey(k):
        parts = k.split('#')[0].split(':')
        out = [parts[0]]
        for p in parts[1:]:
            try:
                out.append(int(p.lstrip('cr'), 16))
            except ValueError:
                out.append(0)
        out.append(k)
        return out
    keys = sorted(units, key=sortkey)
    n = 0
    for i in range(0, len(keys), size):
        chunk = {k: (units[k]['t'] if isinstance(units[k], dict) else units[k]) for k in keys[i:i + size]}
        path = os.path.join(outdir, 'b%03d.json' % n)
        if os.path.exists(path):
            old = json.load(open(path, encoding='utf-8'))
            if old == chunk:
                n += 1
                continue
        json.dump(chunk, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        n += 1
    print('%d batches of %d in %s' % (n, size, outdir))


def tags_of(s):
    return [m.group(1) for m in TOKEN.finditer(s)]


def validate_one(src, dst):
    """-> list of problems"""
    errs = []
    if set(src) != set(dst):
        miss = set(src) - set(dst)
        extra = set(dst) - set(src)
        if miss:
            errs.append('missing %d keys, e.g. %s' % (len(miss), sorted(miss)[:3]))
        if extra:
            errs.append('extra %d keys, e.g. %s' % (len(extra), sorted(extra)[:3]))
    for k in src:
        if k not in dst:
            continue
        v = dst[k]
        if not isinstance(v, str) or not v:
            # a pure conjugation fragment ("われ") may legitimately become empty
            if len(TOKEN.sub('', src[k]).strip()) > 3:
                errs.append('%s: empty' % k)
            continue
        if any(ord(c) > 126 for c in v):
            bad = sorted({c for c in v if ord(c) > 126})[:5]
            errs.append('%s: non-ASCII %r' % (k, bad))
        st = [t for t in tags_of(src[k]) if t not in FREE]
        dt = [t for t in tags_of(v) if t not in FREE]
        if st != dt:
            errs.append('%s: tags differ src=%s dst=%s' % (k, st, dt))
        if any(ord(c) < 32 for c in v):
            errs.append('%s: control byte in translation' % k)
        lim = limit_of(k)
        if lim and len(v) > lim:
            errs.append('%s: %d chars > limit %d' % (k, len(v), lim))
    return errs


def validate(units, trdir, prefix):
    files = sorted(f for f in os.listdir(trdir) if f.startswith(prefix) and f.endswith('.json'))
    done, bad, total = 0, 0, 0
    for f in files:
        dst = json.load(open(os.path.join(trdir, f), encoding='utf-8'))
        src = {k: (units[k]['t'] if isinstance(units[k], dict) else units[k]) for k in dst if k in units}
        errs = validate_one(src, dst)
        total += len(dst)
        done += len(dst)
        if errs:
            bad += 1
            print('%s: %d problems' % (f, len(errs)))
            for e in errs[:5]:
                print('   ', e)
    print('validated %d files, %d units, %d files with problems' % (len(files), total, bad))
    return bad


def merge(trdir, out):
    """Combine the batch files of one language into a single translation file."""
    merged = {}
    files = sorted(f for f in os.listdir(trdir) if f.endswith('.json'))
    for f in files:
        merged.update(json.load(open(os.path.join(trdir, f), encoding='utf-8')))
    json.dump(merged, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
    print('merged %d files, %d keys -> %s' % (len(files), len(merged), out))


def coverage(units, trdir):
    """How much of units.json has a translation, per source file."""
    have = {}
    for f in sorted(os.listdir(trdir)):
        if f.endswith('.json'):
            have.update(json.load(open(os.path.join(trdir, f), encoding='utf-8')))
    total = {}
    done = {}
    for k in units:
        src = k.split(':')[0]
        total[src] = total.get(src, 0) + 1
        if k in have:
            done[src] = done.get(src, 0) + 1
    miss = 0
    for src in sorted(total):
        d, t = done.get(src, 0), total[src]
        miss += t - d
        if d < t:
            print('%-8s %4d/%-4d' % (src, d, t))
    print('total %d/%d units, %d missing' % (sum(done.values()), sum(total.values()), miss))
    return miss


if __name__ == '__main__':
    if sys.argv[1] == 'coverage':
        units = json.load(open(sys.argv[2], encoding='utf-8'))
        sys.exit(1 if coverage(units, sys.argv[3]) else 0)
    elif sys.argv[1] == 'merge':
        merge(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == 'split':
        units = json.load(open(sys.argv[2], encoding='utf-8'))
        split(units, sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 200)
    elif sys.argv[1] == 'validate':
        units = json.load(open(sys.argv[2], encoding='utf-8'))
        sys.exit(1 if validate(units, sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else 'b') else 0)
