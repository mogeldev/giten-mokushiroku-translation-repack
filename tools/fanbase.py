#!/usr/bin/env python
"""Use an existing (fan) translation as the base and fill its gaps with our translation.

  python fanbase.py prepare <orig DDS98 dir> <base DDS98 dir> <lang dir> <out lang dir>

The base image is a third-party patch of the same game.  Its script text wins; only units
that are still Japanese in the base get our machine translation (looked up by identical
Japanese source text, preferring the same file).  Writes into <out lang dir>:

  scripts.json   fill-ins keyed by the BASE image's unit keys
  exe.json       our EXE strings for slots the base left Japanese
  qol.json       copied
Tables, P names, map and place names are left to the base (it covers them completely).
"""
import os, sys, json, re, struct
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import msfile, exefile

# ops a translator may add/remove freely: dictionary calls 1..8 plus every text formatting tag
TEXT_OPS = set(range(1, 9)) | set(msfile.TEXT_TAGS)

JP = re.compile(r'[\u3040-\u30ff\u4e00-\u9fff\uff66-\uff9f]')
TAG = re.compile(r'\{[^{}]*\}')


def text(v):
    return v['t'] if isinstance(v, dict) else v


def japanese(s):
    return bool(JP.search(TAG.sub('', s)))


def units_of(D, tmp_json):
    msfile.extract(D, tmp_json)
    return json.load(open(tmp_json, encoding='utf-8'))


def _jump_defects(ch):
    """number of jumps landing mid-instruction; None if the chunk does not decode"""
    try:
        recs = msfile.parse_chunk(ch)
        starts, jl = set(), []
        for r in recs:
            items, js = msfile.items_of(r)
            starts.update(r.off + it[0] for it in items)
            starts.add(r.off + len(r.payload))
            jl += [r.off + t for _, t in js]
    except (ValueError, AssertionError, IndexError):
        return None
    return sum(1 for T in jl if T not in starts and T != len(ch))


def broken_chunks(orig, base):
    """Chunks the base patch broke (jump integrity worse than the original)."""
    bad = set()
    for path in msfile.script_files(base):
        stem = os.path.basename(path)[:-4]
        pre, fid = msfile.parse_name(path)
        oc = msfile.load(os.path.join(orig, stem + '.BIN'), pre, fid)
        bc = msfile.load(path, pre, fid)
        for ci, (a, b) in enumerate(zip(oc, bc)):
            if a != b and _jump_defects(a) != _jump_defects(b):
                bad.add((stem, ci))
    return bad


def _anchors(rec):
    """-> (resolve, key_of, ops, jumps)
    A jump target is identified by (index of the next real op, landed on text?).  Real ops are
    the non-text instructions, which a translation must keep; text, dictionary calls and
    formatting tags in front of them may change freely."""
    items, js = msfile.items_of(rec)
    is_text = [it[2] == 'text' or (it[2] == 'op' and it[3][0] in TEXT_OPS) for it in items]
    real = [i for i, t in enumerate(is_text) if not t]
    ops = [items[i][3][0] if items[i][2] == 'op' else items[i][2] for i in real]
    pos = [it[0] for it in items]

    # format tags (not dictionary calls / glyphs) inside a text run, in order; translations keep
    # them, so "the n-th tag before real op j" survives a retranslation
    def tags_before(j):
        i = real[j] if j < len(real) else len(items)
        k = i
        while k > 0 and is_text[k - 1]:
            k -= 1
        return [m for m in range(k, i) if items[m][2] == 'op' and items[m][3][0] in msfile.TEXT_TAGS], k

    def key_of(off):
        if off == len(rec.payload):
            return ('end',)
        if off not in pos:
            return None
        i = pos.index(off)
        j = next((n for n, r in enumerate(real) if r >= i), len(real))
        if not is_text[i]:
            return (j, False)
        tags, start = tags_before(j)
        if i == start:
            return (j, True)
        # inside a text run: allowed only directly on a format tag
        if i in tags:
            return (j, 'tag', len(tags) - tags.index(i), items[i][3][0])
        return None

    def resolve(key):
        if key == ('end',):
            return len(rec.payload)
        j, text = key[0], key[1]
        i = real[j] if j < len(real) else len(items)
        if text is False:
            return pos[i]
        tags, start = tags_before(j)
        if text == 'tag':
            back, op = key[2], key[3]
            if back > len(tags) or items[tags[-back]][3][0] != op:
                raise ValueError('format tag sequence changed')
            return pos[tags[-back]]
        return pos[start] if start < len(items) else len(rec.payload)

    return resolve, key_of, ops, js


def repair_jumps(och, bch):
    """Recompute the base chunk's jump displacements from the original's targets.
    Works when every record keeps its op sequence (only text changed).  -> bytes or None"""
    try:
        orecs, brecs = msfile.parse_chunk(och), msfile.parse_chunk(bch)
        if [r.rid for r in orecs] != [r.rid for r in brecs]:
            return None
        oa = {r.rid: _anchors(r) for r in orecs}
        ba = {r.rid: _anchors(r) for r in brecs}
    except (ValueError, AssertionError, IndexError):
        return None
    out = bytearray(bch)
    bmap = {r.rid: r for r in brecs}
    for orec in orecs:
        _, _, oops, ojs = oa[orec.rid]
        _, _, bops, bjs = ba[orec.rid]
        if oops != bops or len(ojs) != len(bjs):
            return None
        for (ow, ot), (bw, _) in zip(ojs, bjs):
            T = orec.off + ot
            dst = next((r for r in orecs if r.off <= T <= r.off + len(r.payload)), None)
            if dst is None:
                return None
            key = oa[dst.rid][1](T - dst.off)
            if key is None:
                return None                      # original jumps mid-instruction / into text
            try:
                new_t = bmap[dst.rid].off + ba[dst.rid][0](key)
            except (ValueError, IndexError):
                return None
            word = bmap[orec.rid].off + bw
            struct.pack_into('<H', out, word, (new_t - (word + 2)) & 0xFFFF)
    return bytes(out)


def restore_broken(orig, base, bad):
    """Repair the base chunk's jumps; if that is impossible put the original chunk back."""
    repaired, restored = [], []
    for stem in sorted({s for s, _ in bad}):
        path = os.path.join(base, stem + '.BIN')
        pre, fid = msfile.parse_name(path)
        oc = msfile.load(os.path.join(orig, stem + '.BIN'), pre, fid)
        bc = msfile.load(path, pre, fid)
        for s, ci in sorted(bad):
            if s != stem:
                continue
            fixed = repair_jumps(oc[ci], bc[ci])
            if fixed is not None and _jump_defects(fixed) == _jump_defects(oc[ci]):
                bc[ci] = fixed
                repaired.append('%s:c%02x' % (s, ci))
            else:
                bc[ci] = oc[ci]
                restored.append('%s:c%02x' % (s, ci))
        open(path, 'wb').write(msfile.encode_chunks(bc, pre, fid))
    return repaired, restored


def prepare(orig, base, lang, out, overrides=None):
    os.makedirs(out, exist_ok=True)
    bad = broken_chunks(orig, base)
    # fan text of chunks we must replace by the original: remember it, re-apply as translation
    salvage = {}
    if bad:
        tmpu = os.path.join(out, '_salvage_all.json')
        before = units_of(base, tmpu)
        repaired, restored = restore_broken(orig, base, bad)
        keep = set(restored)
        salvage = {k: text(v) for k, v in before.items()
                   if ':'.join(k.split(':')[:2]) in keep and not japanese(text(v))}
        print('base patch: %d script chunks with broken jumps; repaired %d, rebuilt from original %d '
              '(%d fan lines re-applied as text)' % (len(bad), len(repaired), len(restored), len(salvage)))
    ml = json.load(open(os.path.join(lang, 'scripts.json'), encoding='utf-8'))
    u_orig = units_of(orig, os.path.join(out, '_orig_units.json'))
    u_base = units_of(base, os.path.join(out, '_base_units.json'))
    by_text = defaultdict(list)
    for k, v in u_orig.items():
        by_text[text(v)].append(k)
    fill, miss = {}, {}
    # restored chunks: fan line -> original key, paired per record in key order
    if salvage:
        def per_rec(keys):
            g = defaultdict(list)
            for k in keys:
                f, c, r, o = k.split(':')
                base_off, _, dup = o.partition('#')
                g[(f, c, r)].append((int(base_off, 16), int(dup or 0), k))
            return {r: [x[2] for x in sorted(v)] for r, v in g.items()}
        fan_units = json.load(open(os.path.join(out, '_salvage_all.json'), encoding='utf-8'))
        fan_g = per_rec(fan_units)
        base_g = per_rec(k for k in u_base if ':'.join(k.split(':')[:2]) in
                         {':'.join(s.split(':')[:2]) for s in salvage})
        got = 0
        for rec, bkeys in base_g.items():
            fkeys = fan_g.get(rec, [])
            if len(fkeys) != len(bkeys):
                continue
            for bk, fk in zip(bkeys, fkeys):
                v = text(fan_units[fk])
                if not japanese(v):
                    fill[bk] = v
                    got += 1
        print('salvaged fan lines placed: %d' % got)
    for k, v in u_base.items():
        s = text(v)
        if not japanese(s) or k in fill:
            continue
        cands = by_text.get(s, [])
        same = [c for c in cands if c.split(':')[0] == k.split(':')[0]] or cands
        hit = next((c for c in same if c in ml), None)
        if hit:
            fill[k] = ml[hit]
        else:
            miss[k] = s
    if overrides and os.path.exists(overrides):
        extra = json.load(open(overrides, encoding='utf-8'))
        for k, v in extra.items():
            if k in miss:
                fill[k] = v
                del miss[k]
    # the base sometimes keeps a different tag sequence than the original (it re-ordered or
    # dropped tags); align every fill-in with the tag order of the line it replaces
    import tagfix
    for k in list(fill):
        if k in u_base:
            fill[k], _, _ = tagfix.repair(text(u_base[k]), fill[k])
    json.dump(fill, open(os.path.join(out, 'scripts.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=0, sort_keys=True)
    json.dump(miss, open(os.path.join(out, 'missing.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=0, sort_keys=True)

    # EXE: keep the base's translation, fill only slots that are still Japanese
    ex = json.load(open(os.path.join(lang, 'exe.json'), encoding='utf-8'))
    _, _, img = exefile.image(base)
    keep = {}
    for k, v in ex.items():
        off = int(k.split(':')[1], 16)
        if any(b >= 0x80 for b in img[off:img.index(0, off)]):
            keep[k] = v
    json.dump(keep, open(os.path.join(out, 'exe.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=0, sort_keys=True)
    # map / place names: only where the base is still Japanese
    import mapname, etplace
    for name, mod in (('mapnames.json', mapname), ('places.json', etplace)):
        p = os.path.join(lang, name)
        if not os.path.exists(p):
            continue
        tmp = os.path.join(out, '_' + name)
        mod.extract(base, tmp)
        left = {k for k, v in json.load(open(tmp, encoding='utf-8')).items() if japanese(text(v))}
        os.remove(tmp)
        ours = {k: v for k, v in json.load(open(p, encoding='utf-8')).items() if k in left}
        json.dump(ours, open(os.path.join(out, name), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        print('%s: %d fill-ins' % (name, len(ours)))
    for name in ('qol.json', 'meta.json'):
        p = os.path.join(lang, name)
        if os.path.exists(p):
            open(os.path.join(out, name), 'w', encoding='utf-8').write(open(p, encoding='utf-8').read())
    for f in ('_orig_units.json', '_base_units.json', '_salvage_all.json'):
        if os.path.exists(os.path.join(out, f)):
            os.remove(os.path.join(out, f))
    print('base units still Japanese: %d -> filled %d, unfilled %d; exe fills %d'
          % (len(fill) + len(miss), len(fill), len(miss), len(keep)))
    return len(miss)


if __name__ == '__main__':
    if len(sys.argv) < 6 or sys.argv[1] != 'prepare':
        raise SystemExit(__doc__)
    prepare(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5],
            sys.argv[6] if len(sys.argv) > 6 else None)
