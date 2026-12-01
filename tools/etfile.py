#!/usr/bin/env python
"""ET text tables: items (ET0001) and skills/spells (ET0004).

Chunk layout: one or two u16 offset tables at the chunk start, then records.  A record is
a binary header, the name (NUL terminated), the description (NUL terminated).  Typing
changes record sizes, so every table entry is remapped; the tables sit in front of the
records, so their own positions do not move.

  python etfile.py extract <DDS98 dir> <out.json>
  python etfile.py apply   <DDS98 dir> <tr.json> <out dir>
  python etfile.py selftest <DDS98 dir>
"""
import os, sys, json, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gmt_container as G

ET_ID = {'ET0001': 1, 'ET0004': 4}
MAXLEN = {'ET0001:n': 20, 'ET0001:d': 52, 'ET0004:n': 16, 'ET0004:d': 40}


def u16(b, o):
    return struct.unpack_from('<H', b, o)[0]


def chunk_of(D, name):
    return G.decode(open(os.path.join(D, name + '.BIN'), 'rb').read(), 'ET', ET_ID[name])


def layout(name, ch):
    """-> (tables[(entry_pos, count)], starts[(pos, key)])"""
    if name == 'ET0001':
        n = u16(ch, 0)
        offs = [u16(ch, 2 + 2 * i) for i in range(n)]
        return [(2, n)], [(off, i) for i, off in enumerate(offs[1:], 1)]
    n = u16(ch, 0)
    offs = [u16(ch, 2 + 2 * i) for i in range(n)]
    sub = 2 + 2 * n
    m = (offs[0] - sub) // 2
    offs2 = [u16(ch, sub + 2 * i) for i in range(m)]
    return [(2, n), (sub, m)], [(off, i) for i, off in enumerate(offs + offs2)]


def records(ch, starts):
    out = {}
    for i, (off, key) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(ch)
        out[key] = ch[off:end]
    return out


def split_rec(rec):
    """-> (name_pos, name, desc_pos, desc) inside rec, header skipped.
    Record = header + [de NN [dd MM]] + name\\0 + desc\\0 (docs/text.md)."""
    segs = rec.split(b'\0')
    if len(segs) < 3:
        return None
    desc = segs[-2]
    npart = segs[-3]
    s = 0
    for i, c in enumerate(npart):
        if c < 0x20:
            s = i + 1
    while s < len(npart) - 1 and npart[s] < 0x80 and npart[s + 1] >= 0x81:
        s += 1
    name = npart[s:]
    while len(name) > 2 and name[0] in (0xDE, 0xDD):
        name = name[2:]
    npos = sum(len(x) + 1 for x in segs[:-3]) + s
    dpos = npos + len(name) + 1
    return npos, name, dpos, desc


def extract(D, out_json):
    units = {}
    for name in ('ET0001', 'ET0004'):
        ch = chunk_of(D, name)[0]
        tables, starts = layout(name, ch)
        recs = records(ch, starts)
        ok = 0
        for key, rec in sorted(recs.items()):
            sp = split_rec(rec)
            if not sp:
                continue
            _, nb, _, db = sp
            try:
                n, d = nb.decode('cp932'), db.decode('cp932')
            except UnicodeDecodeError:
                continue
            units['%s:%03d:n' % (name, key)] = n
            units['%s:%03d:d' % (name, key)] = d
            ok += 1
        print('%s: %d records' % (name, ok))
    json.dump(units, open(out_json, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
    print('extracted %d ET text units' % len(units))


def apply_edits(ch, edits, tables):
    """edits [(pos, old_len, new_bytes)]; returns the rebuilt chunk."""
    edits = sorted(edits)
    segs, out, p = [], bytearray(), 0
    for pos, olen, new in edits:
        assert pos >= p, 'overlapping edits'
        segs.append((p, pos, len(out)))
        out += ch[p:pos]
        segs.append((pos, pos + olen, len(out)))
        out += new
        p = pos + olen
    segs.append((p, len(ch), len(out)))
    out += ch[p:]

    def m(x):
        for a, b, nb in segs:
            if a <= x < b:
                return nb + (x - a)
        return None

    for base, cnt in tables:
        for i in range(cnt):
            assert m(base + 2 * i) == base + 2 * i, 'table moved'
            v = u16(ch, base + 2 * i)
            nv = m(v)
            if nv is not None:
                struct.pack_into('<H', out, base + 2 * i, nv)
    return bytes(out)


def apply(D, tr_json, outdir):
    tr = json.load(open(tr_json, encoding='utf-8'))
    os.makedirs(outdir, exist_ok=True)
    for name in ('ET0001', 'ET0004'):
        ch = chunk_of(D, name)[0]
        tables, starts = layout(name, ch)
        recs = records(ch, starts)
        by_key = {k: off for off, k in starts}
        edits = []
        for key, rec in sorted(recs.items()):
            sp = split_rec(rec)
            if not sp:
                continue
            npos, nb, dpos, db = sp
            base = by_key[key]
            kn, kd = '%s:%03d:n' % (name, key), '%s:%03d:d' % (name, key)
            if kn in tr:
                edits.append((base + npos, len(nb), tr[kn].encode('ascii')))
            if kd in tr and db:
                edits.append((base + dpos, len(db), tr[kd].encode('ascii')))
        new = apply_edits(ch, edits, tables)
        open(os.path.join(outdir, name + '.BIN'), 'wb').write(encode([new], ET_ID[name]))
        print('%s: %d edits, %d -> %d bytes' % (name, len(edits), len(ch), len(new)))


def encode(chunks, fid):
    flags = G.xor_flags('ET', fid, chunks)
    out = bytearray()
    for c, x in zip(chunks, flags):
        body = c
        if x:
            k = (len(c) & 0xFF) ^ (len(c) >> 8)
            enc = bytearray()
            for b in c:
                enc.append(b ^ k)
                k = enc[-1]
            body = bytes(enc)
        out += struct.pack('<H', len(body)) + body
    return bytes(out)


def selftest(D):
    bad = 0
    for name in ('ET0001', 'ET0004'):
        raw = open(os.path.join(D, name + '.BIN'), 'rb').read()
        ch = chunk_of(D, name)[0]
        tables, starts = layout(name, ch)
        if encode([apply_edits(ch, [], tables)], ET_ID[name]) != raw:
            bad += 1
            print('MISMATCH', name)
    print('ET selftest: %d mismatches' % bad)
    return bad


if __name__ == '__main__':
    if sys.argv[1] == 'extract':
        extract(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == 'apply':
        apply(sys.argv[2], sys.argv[3], sys.argv[4])
    elif sys.argv[1] == 'selftest':
        sys.exit(1 if selftest(sys.argv[2]) else 0)
    else:
        raise SystemExit(__doc__)
