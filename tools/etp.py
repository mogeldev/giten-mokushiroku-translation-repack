#!/usr/bin/env python
"""P (unit record) name patch: the 16-byte name field at payload[54:70].

  python etp.py p-extract <DDS98 dir> <out.json>
  python etp.py p-apply   <DDS98 dir> <tr.json> <out dir>
  python etp.py p-selftest <DDS98 dir>
"""
import os, sys, json, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gmt_container as G
import script_decode as S

NAME_OFF, NAME_LEN = 54, 16


def p_files(D):
    return sorted(f for f in os.listdir(D) if f.upper().startswith('P2') and f.upper().endswith('.BIN'))


def load_p(D, fn):
    raw = open(os.path.join(D, fn), 'rb').read()
    return G.decode(raw, 'P', int(fn[1:5], 16))


def name_of(chunk):
    return chunk[NAME_OFF:NAME_OFF + NAME_LEN].split(b'\0')[0].decode('cp932', 'replace')


def p_extract(D, out_json):
    W = S.World(D)
    units = {}
    for fn in p_files(D):
        try:
            ch = load_p(D, fn)[0]
        except Exception as e:
            print('skip', fn, e)
            continue
        n = name_of(ch)
        if not n:
            continue
        units[fn[:-4]] = n
    json.dump(units, open(out_json, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
    print('extracted %d P names' % len(units))


def p_apply(D, tr_json, outdir):
    tr = json.load(open(tr_json, encoding='utf-8'))
    os.makedirs(outdir, exist_ok=True)
    n = 0
    for fn in p_files(D):
        key = fn[:-4]
        chunks = load_p(D, fn)
        ch = bytearray(chunks[0])
        val = tr.get(key, tr.get('PN:' + key))
        if val is not None:
            b = val.encode('ascii')
            if len(b) > NAME_LEN - 1:
                raise ValueError('%s: name too long (%d > %d): %r' % (key, len(b), NAME_LEN - 1, val))
            ch[NAME_OFF:NAME_OFF + NAME_LEN] = b'\0' * NAME_LEN
            ch[NAME_OFF:NAME_OFF + len(b)] = b
        out = gmt_encode([bytes(ch)], 'P', int(fn[1:5], 16))
        open(os.path.join(outdir, fn), 'wb').write(out)
        n += 1
    print('wrote %d P files' % n)


def gmt_encode(chunks, prefix, fid):
    flags = G.xor_flags(prefix, fid, chunks)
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


def p_selftest(D):
    bad = 0
    for fn in p_files(D):
        raw = open(os.path.join(D, fn), 'rb').read()
        chunks = load_p(D, fn)
        out = gmt_encode(chunks, 'P', int(fn[1:5], 16))
        if out != raw:
            bad += 1
            print('MISMATCH', fn)
    print('P selftest: %d files, %d mismatches' % (len(p_files(D)), bad))
    return bad


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'p-extract':
        p_extract(sys.argv[2], sys.argv[3])
    elif cmd == 'p-apply':
        p_apply(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == 'p-selftest':
        sys.exit(1 if p_selftest(sys.argv[2]) else 0)
    else:
        raise SystemExit(__doc__)
