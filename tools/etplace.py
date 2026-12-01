#!/usr/bin/env python
"""Place names in ET000D chunk 1 (the list of Tokyo area names shown on the map screens).

Layout of chunk 1: [u16 count][u16 offsets[count]] then NUL-terminated strings; entry i is
the span offsets[i]..offsets[i+1].  Offsets are rebuilt on write, so a translation may be
longer than the Japanese text - but the screens are narrow, keep it short.

  python etplace.py extract <DDS98 dir> <out.json>
  python etplace.py apply   <DDS98 dir> <tr.json> <out dir>
"""
import os, sys, json, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import progress
import etfile, gmt_container as G

FILE = 'ET000D'
FID = 0x0D
CHUNK = 1


def load_chunk(D):
    path = os.path.join(D, FILE + '.BIN')
    return G.decode(open(path, 'rb').read(), 'ET', FID)


def spans(ch):
    cnt = struct.unpack_from('<H', ch, 0)[0]
    offs = [struct.unpack_from('<H', ch, 2 + 2 * i)[0] for i in range(cnt)]
    return cnt, offs


def extract(D, out_json):
    ch = load_chunk(D)[CHUNK]
    cnt, offs = spans(ch)
    units = {}
    for i in range(cnt):
        a = offs[i]
        b = offs[i + 1] if i + 1 < cnt else len(ch)
        raw = ch[a:b].split(b'\0')[0]
        try:
            t = raw.decode('cp932')
        except UnicodeDecodeError:
            continue
        if not t.strip(' \u3000'):
            continue
        units['ET000D:%03d' % i] = t
    json.dump(units, open(out_json, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
    progress.detail('extracted %d place names' % len(units))


def apply(D, tr_json, outdir):
    chunks = load_chunk(D)
    ch = bytearray(chunks[CHUNK])
    cnt, offs = spans(ch)
    tr = json.load(open(tr_json, encoding='utf-8'))
    strings = []
    for i in range(cnt):
        a = offs[i]
        b = offs[i + 1] if i + 1 < cnt else len(ch)
        raw = bytes(ch[a:b])
        key = 'ET000D:%03d' % i
        if key in tr:
            new = tr[key].encode('ascii') + b'\0'
            if len(new) > len(raw) and len(ch) + len(new) - len(raw) > 0xFFF0:
                raise SystemExit('%s: chunk would overflow' % key)
            strings.append(new)
        else:
            strings.append(raw)
    out = bytearray(struct.pack('<H', cnt))
    body = bytearray()
    base = 2 + 2 * cnt
    for s in strings:
        out += struct.pack('<H', base + len(body))
        body += s
    out += body
    chunks[CHUNK] = bytes(out)
    os.makedirs(outdir, exist_ok=True)
    open(os.path.join(outdir, FILE + '.BIN'), 'wb').write(etfile.encode(chunks, FID))
    print('patched %d place names in %s' % (len(tr), FILE))


if __name__ == '__main__':
    if sys.argv[1] == 'extract':
        extract(sys.argv[2], sys.argv[3])
    else:
        apply(sys.argv[2], sys.argv[3], sys.argv[4])
