#!/usr/bin/env python
"""Map/area names inside M*.BIN (the string the HUD shows next to the floor).

Layout: chunk = [u16 0][u16 name_off] ... name (SJIS/半角kana) NUL ... then a u16 table.
The name is replaced in place with NUL padding, so the table never moves - an English name
must fit the original byte length.

  python mapname.py extract <DDS98 dir> <out.json>
  python mapname.py apply   <DDS98 dir> <tr.json> <out dir>
"""
import os, sys, json, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import progress
import gmt_container as G


def map_files(D):
    out = []
    for f in sorted(os.listdir(D)):
        stem = f.upper()[:-4]
        if stem.startswith('M') and len(stem) == 5 and all(c in '0123456789ABCDEF' for c in stem[1:]):
            out.append(f)
    return out


def chunk(D, fn):
    return G.decode(open(os.path.join(D, fn), 'rb').read(), 'M', int(fn[1:5], 16))[0]


def name_span(ch):
    """-> (offset, length) of the name without the NUL, or None."""
    if len(ch) < 4:
        return None
    off = struct.unpack_from('<H', ch, 2)[0]
    if not (4 <= off < len(ch)):
        return None
    end = ch.find(0, off)
    if end < 0 or end == off:
        return None
    return off, end - off


def extract(D, out_json):
    units = {}
    for fn in map_files(D):
        ch = chunk(D, fn)
        sp = name_span(ch)
        if not sp:
            continue
        off, ln = sp
        try:
            t = ch[off:off + ln].decode('cp932')
        except UnicodeDecodeError:
            continue
        if not any(ord(c) > 0x7f for c in t):
            continue
        units[fn[:-4]] = {'t': t, 'max': ln}
    json.dump(units, open(out_json, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
    progress.detail('extracted %d map names' % len(units))


def apply(D, tr_json, outdir):
    tr = json.load(open(tr_json, encoding='utf-8'))
    os.makedirs(outdir, exist_ok=True)
    n = 0
    for fn in map_files(D):
        raw = open(os.path.join(D, fn), 'rb').read()
        chunks = G.decode(raw, 'M', int(fn[1:5], 16))
        ch = bytearray(chunks[0])
        key = fn[:-4]
        if key in tr:
            sp = name_span(ch)
            if not sp:
                continue
            off, ln = sp
            b = tr[key].encode('ascii') if isinstance(tr[key], str) else tr[key]['en'].encode('ascii')
            if len(b) > ln:
                raise ValueError('%s: %d > %d bytes: %r' % (key, len(b), ln, tr[key]))
            ch[off:off + ln] = b + b'\0' * (ln - len(b))
            n += 1
        out = bytearray()
        k = (len(ch) & 0xFF) ^ (len(ch) >> 8)
        enc = bytearray()
        for byte in ch:
            enc.append(byte ^ k)
            k = enc[-1]
        out += struct.pack('<H', len(ch)) + bytes(enc)
        open(os.path.join(outdir, fn), 'wb').write(bytes(out))
    print('patched %d map names' % n)


if __name__ == '__main__':
    if sys.argv[1] == 'extract':
        extract(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == 'apply':
        apply(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        raise SystemExit(__doc__)
