#!/usr/bin/env python
"""Collapse the remaining work by source text, and expand results back to every key.

Many script runs repeat the same Japanese line (the ID* files in particular).  Translating
each copy wastes agent time, so only one representative per distinct source text is sent to
translation; the result is copied to the other keys afterwards.

  python dedupe.py prep <units.json> <have dir> <out units.json> <out batches dir> [size]
  python dedupe.py expand <units.json> <tr dir> <extra tr dir> <out.json>
"""
import os, sys, json, glob


def load_dir(d):
    out = {}
    for f in sorted(glob.glob(os.path.join(d, '*.json'))):
        try:
            out.update(json.load(open(f, encoding='utf-8')))
        except Exception:
            pass
    return out


def src(units, k):
    v = units[k]
    return v['t'] if isinstance(v, dict) else v


def prep(units_path, have_dirs, out_units, out_batches, size=100):
    units = json.load(open(units_path, encoding='utf-8'))
    have = {}
    for d in have_dirs:
        have.update(load_dir(d))
    rem = {k: src(units, k) for k in units if k not in have}
    groups = {}
    for k, t in rem.items():
        groups.setdefault(t, []).append(k)
    # texts already translated under another key: reuse directly
    known = {src(units, k): have[k] for k in have if k in units}
    reps = {}
    reused = 0
    for t, keys in groups.items():
        if t in known:
            reused += len(keys)
            continue
        reps[keys[0]] = t
    os.makedirs(out_batches, exist_ok=True)
    for f in glob.glob(os.path.join(out_batches, 'b*.json')):
        os.remove(f)
    keys = sorted(reps)
    n = 0
    for i in range(0, len(keys), size):
        chunk = {k: reps[k] for k in keys[i:i + size]}
        json.dump(chunk, open(os.path.join(out_batches, 'b%03d.json' % n), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=0, sort_keys=True)
        n += 1
    json.dump({k: {'t': reps[k]} for k in keys}, open(out_units, 'w', encoding='utf-8'),
              ensure_ascii=False, indent=0, sort_keys=True)
    print('remaining keys %d, distinct texts %d, reused %d, to translate %d in %d batches'
          % (len(rem), len(groups), reused, len(reps), n))
    return n


def expand(units_path, tr_dirs, out_json):
    units = json.load(open(units_path, encoding='utf-8'))
    tr = {}
    for d in tr_dirs:
        tr.update(load_dir(d))
    by_text = {}
    for k, v in tr.items():
        if k in units:
            by_text[src(units, k)] = v
    out = dict(tr)
    filled = 0
    for k in units:
        if k in out:
            continue
        t = src(units, k)
        if t in by_text:
            out[k] = by_text[t]
            filled += 1
    json.dump(out, open(out_json, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
    print('expanded to %d keys (%d filled from identical source text)' % (len(out), filled))
    return len(out)


if __name__ == '__main__':
    if sys.argv[1] == 'prep':
        prep(sys.argv[2], sys.argv[3].split(';'), sys.argv[4], sys.argv[5],
             int(sys.argv[6]) if len(sys.argv) > 6 else 100)
    elif sys.argv[1] == 'expand':
        expand(sys.argv[2], sys.argv[3].split(';'), sys.argv[4])
    else:
        raise SystemExit(__doc__)
