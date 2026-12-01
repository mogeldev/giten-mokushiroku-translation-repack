#!/usr/bin/env python
"""ET name lists: area names (ET0010) and map object labels (ET0101).

ET0010: u16 count, then fixed 29-byte records = [u16 id][26-byte space-padded name][00].
ET0101: u16 count, u16 offset table (count entries), then NUL-terminated strings.

  python etnames.py extract <DDS98 dir> <out.json>
  python etnames.py apply   <DDS98 dir> <tr.json> <out dir>
  python etnames.py selftest <DDS98 dir>
"""
import os, sys, json, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gmt_container as G

ET_ID = {'ET0010': 0x10, 'ET0101': 0x101, 'ET0000': 0x00}
WIDTH = {'ET0010': 26}
TABLE_CHUNKS = {'ET0000': (2, 3, 4, 5)}      # chunk 0/1 are binary


def u16(b, o):
    return struct.unpack_from('<H', b, o)[0]


def chunk_of(D, name):
    return G.decode(open(os.path.join(D, name + '.BIN'), 'rb').read(), 'ET', ET_ID[name])


def items(name, ch, ci=0):
    """-> [(key_offset, text)] for one chunk"""
    n = u16(ch, 0)
    out = []
    if name == 'ET0010':
        for i in range(n):
            off = 2 + i * 29 + 2
            raw = ch[off:off + WIDTH[name]]
            t = raw.decode('cp932', 'replace').rstrip(' \u3000')
            if t:
                out.append((off, t))
    else:
        for i in range(n):
            off = u16(ch, 2 + 2 * i)
            if off >= len(ch):
                continue
            # the table points at the NUL byte just before the string (verified for ET0101)
            if ch[off] == 0:
                off += 1
            end = ch.index(0, off) if 0 in ch[off:] else len(ch)
            t = ch[off:end].decode('cp932', 'replace')
            if t:
                out.append((off, t))
    return out


def chunks_of(name, D):
    """-> {chunk_index: chunk bytes} for the chunks that hold names"""
    chs = chunk_of(D, name)
    return {i: c for i, c in enumerate(chs) if i in TABLE_CHUNKS.get(name, (i,))}


def extract(D, out_json):
    units = {}
    for name in ('ET0010', 'ET0101', 'ET0000'):
        for ci, ch in chunks_of(name, D).items():
            for off, t in items(name, ch, ci):
                if any(ord(c) > 0x7f for c in t):
                    units['%s:c%d:%04x' % (name, ci, off)] = t
    json.dump(units, open(out_json, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
    print('extracted %d ET name units' % len(units))


def apply(D, tr_json, outdir):
    tr = json.load(open(tr_json, encoding='utf-8'))
    os.makedirs(outdir, exist_ok=True)
    for name in ('ET0010', 'ET0101', 'ET0000'):
        chunks = chunk_of(D, name)
        new_chunks = list(chunks)
        n_edit = 0
        for ci, ch in chunks_of(name, D).items():
            edits = []
            for off, old in items(name, ch, ci):
                key = '%s:c%d:%04x' % (name, ci, off)
                if key not in tr:
                    continue
                new = tr[key].encode('ascii')
                if name == 'ET0010':
                    if len(new) > WIDTH[name]:
                        raise ValueError('%s too long: %r' % (key, tr[key]))
                    edits.append((off, WIDTH[name], new.ljust(WIDTH[name], b' ')))
                else:
                    oldb = old.encode('cp932')
                    assert ch[off:off + len(oldb)] == oldb
                    edits.append((off, len(oldb), new))
            if edits:
                new_chunks[ci] = rebuild(name, ch, edits)
                n_edit += len(edits)
        open(os.path.join(outdir, name + '.BIN'), 'wb').write(encode(new_chunks, ET_ID[name]))
        print('%s: %d edits' % (name, n_edit))


def rebuild(name, ch, edits):
    edits = sorted(edits)
    segs, out, p = [], bytearray(), 0
    for pos, olen, new in edits:
        assert pos >= p
        segs.append((p, pos, len(out)))
        out += ch[p:pos]
        segs.append((pos, pos + olen, len(out)))
        out += new
        p = pos + olen
    segs.append((p, len(ch), len(out)))
    out += ch[p:]
    if name != 'ET0010':
        n = u16(ch, 0)

        def m(x):
            for a, b, nb in segs:
                if a <= x < b:
                    return nb + (x - a)
            return None
        for i in range(n):
            v = u16(ch, 2 + 2 * i)
            lead = 1 if v < len(ch) and ch[v] == 0 else 0   # table value points at the NUL before the string
            s = v + lead
            ns = m(s)
            if ns is not None:
                struct.pack_into('<H', out, 2 + 2 * i, ns - lead)
    return bytes(out)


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
    for name in ('ET0010', 'ET0101', 'ET0000'):
        raw = open(os.path.join(D, name + '.BIN'), 'rb').read()
        chunks = chunk_of(D, name)
        new = list(chunks)
        for ci, ch in chunks_of(name, D).items():
            new[ci] = rebuild(name, ch, [])
        if encode(new, ET_ID[name]) != raw:
            bad += 1
            print('MISMATCH', name)
    print('ET names selftest: %d mismatches' % bad)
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
