# Container layer for Giten Megami Tensei (DDS98) .BIN files. Spec: ../notes/container.md
# Usage: python -I -X utf8 gmt_container.py <DDS98 dir> <outdir>
import os, sys
from collections import Counter

# per-type layout, from the file-open switch ov20:0600 and its callers (see container.md)
FRAME = {'FC': 4, 'CA': 2, 'M': 2, 'MS': 2, 'P': 2, 'ET': 2, 'ID': 2,
         'A': 0, 'SM': 0, 'SB': 0, 'ST': 0, 'SE': 0}           # 0 = unframed raw file
XOR = {'FC': False, 'CA': False, 'M': True, 'MS': True, 'P': True, 'ID': True,   # ID: judged from data, no reader found
       'A': False, 'SM': False, 'SB': False, 'ST': False, 'SE': False}
# ET: XOR is chosen by each caller per chunk. Known from code: id -> per-chunk flags (last flag repeats).
ET_XOR = {0x0000: [1], 0x0001: [1], 0x0002: [0], 0x0003: [0], 0x0004: [1], 0x0005: [0], 0x0006: [0],
          0x0007: [0], 0x0008: [0], 0x000A: [0], 0x000C: [1], 0x000D: [1], 0x000F: [0], 0x0011: [0],
          0x0012: [0], 0x0019: [0], 0x0020: [0], 0x0021: [0], 0x0028: [0], 0x0030: [0], 0x0031: [0],
          0x0100: [0], 0x0101: [1], 0x10FF: [0], 0x7F00: [1],
          # no static reader (event-script loads, 25ca:05a0); judged from data: SJIS text / offset tables = XOR
          0x0009: [0], 0x000B: [0], 0x000E: [0], 0x0010: [1], 0x0018: [1], 0x0022: [0], 0x0040: [1]}
ET_RAW_RANGE = (0x1000, 0x10FE)   # 358e:acb3 opens ET(0x1000+n) with the raw reader 07b1:02b2

def unxor(c, n=None):
    """07b1:0150 + 07b1:0156 (ov20:0000/0072): key = lo^hi of the u16 length, then p[i] = c[i]^key, key = c[i]."""
    k = ((len(c) if n is None else n) & 0xFF) ^ ((len(c) if n is None else n) >> 8)
    out = bytearray(len(c))
    for i, b in enumerate(c):
        out[i] = b ^ k; k = b
    return bytes(out)

def split(data, width):
    """Chain of [u16|u32 little-endian length][length bytes] up to exact EOF."""
    if width == 0: return [data]
    out, p = [], 0
    while p < len(data):
        assert p + width <= len(data), 'truncated length field at %d' % p
        n = int.from_bytes(data[p:p+width], 'little'); p += width
        assert p + n <= len(data), 'chunk overruns file at %d' % p
        out.append(data[p:p+n]); p += n
    assert p == len(data)
    return out

def xor_flags(prefix, fid, chunks):
    if prefix in XOR: return [XOR[prefix]] * len(chunks)
    if prefix == 'ET':
        if fid in ET_XOR: f = ET_XOR[fid]; return [bool(f[min(i, len(f)-1)]) for i in range(len(chunks))]
        if ET_RAW_RANGE[0] <= fid <= ET_RAW_RANGE[1]: return [False] * len(chunks)
    # shortcut: ET ids absent from this disc are returned undecoded; add them to ET_XOR if another release has them
    return [False] * len(chunks)

def decode(data, prefix, fid=None):
    """bytes + type prefix (FC, CA, M, ...) [+ hex id from the name] -> list of decoded chunk bytes."""
    prefix = prefix.upper()
    chunks = split(data, FRAME[prefix])
    return [unxor(c) if x else c for c, x in zip(chunks, xor_flags(prefix, fid, chunks))]

def parse_name(fn):
    stem = fn.upper().rsplit('.', 1)[0]
    for pre in sorted(FRAME, key=len, reverse=True):
        rest = stem[len(pre):]
        if stem.startswith(pre) and len(rest) in (3, 4) and all(ch in '0123456789ABCDEF' for ch in rest):
            return pre, int(rest, 16)
    return None, None

def main(src, dst):
    os.makedirs(dst, exist_ok=True)
    cnt, fail, nch = Counter(), Counter(), Counter()
    for fn in sorted(os.listdir(src)):
        if not fn.upper().endswith('.BIN'): continue
        pre, fid = parse_name(fn)
        if pre is None: print('skip (unknown name)', fn); continue
        cnt[pre] += 1
        data = open(os.path.join(src, fn), 'rb').read()
        try:
            ch = decode(data, pre, fid)
            # self-check: framed sizes add back up to the file size
            assert sum(len(c) for c in ch) + FRAME[pre] * len(ch) == len(data)
        except AssertionError as e:
            fail[pre] += 1; print('FAIL', fn, e); continue
        nch[pre] += len(ch)
        for i, c in enumerate(ch):
            with open(os.path.join(dst, '%s.%d.bin' % (fn.rsplit('.', 1)[0].upper(), i)), 'wb') as f: f.write(c)
    print('%-4s %6s %6s %8s' % ('type', 'files', 'fail', 'chunks'))
    for pre in sorted(cnt): print('%-4s %6d %6d %8d' % (pre, cnt[pre], fail[pre], nch[pre]))
    return sum(fail.values())

def _selftest():
    c = bytes([0x10, 0x10, 0x31, 0x31])            # encode/decode round trip of the chain cipher
    p = unxor(c); k = (4 & 0xFF) ^ 0; enc = bytearray()
    for b in p: k ^= b; enc.append(k)
    assert bytes(enc) == c
    assert split(b'\x02\x00ab\x00\x00', 2) == [b'ab', b'']

if __name__ == '__main__':
    _selftest()
    sys.exit(1 if main(sys.argv[1], sys.argv[2]) else 0)
