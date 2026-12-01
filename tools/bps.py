#!/usr/bin/env python
"""Apply a BPS patch (beat format).  python bps.py <patch.bps> <source> <target>"""
import struct, sys, zlib


def _num(d, i):
    v, s = 0, 1
    while True:
        x = d[i]
        i += 1
        v += (x & 0x7F) * s
        if x & 0x80:
            return v, i
        s <<= 7
        v += s


def apply(patch, source):
    if patch[:4] != b'BPS1':
        raise ValueError('not a BPS patch')
    sc, tc, pc = struct.unpack('<III', patch[-12:])
    if zlib.crc32(patch[:-4]) & 0xFFFFFFFF != pc:
        raise ValueError('patch file is corrupt')
    if zlib.crc32(source) & 0xFFFFFFFF != sc:
        raise ValueError('source image does not match the patch (crc %08x expected)' % sc)
    i = 4
    _, i = _num(patch, i)
    tsize, i = _num(patch, i)
    meta, i = _num(patch, i)
    i += meta
    out = bytearray()
    sofs = tofs = 0
    end = len(patch) - 12
    while i < end:
        n, i = _num(patch, i)
        cmd, length = n & 3, (n >> 2) + 1
        if cmd == 0:                                  # SourceRead
            out += source[len(out):len(out) + length]
        elif cmd == 1:                                # TargetRead
            out += patch[i:i + length]
            i += length
        else:
            off, i = _num(patch, i)
            off = (-1 if off & 1 else 1) * (off >> 1)
            if cmd == 2:                              # SourceCopy
                sofs += off
                out += source[sofs:sofs + length]
                sofs += length
            else:                                     # TargetCopy (may overlap)
                tofs += off
                for _ in range(length):
                    out.append(out[tofs])
                    tofs += 1
    if len(out) != tsize or zlib.crc32(out) & 0xFFFFFFFF != tc:
        raise ValueError('patched result failed the CRC check')
    return bytes(out)


if __name__ == '__main__':
    data = apply(open(sys.argv[1], 'rb').read(), open(sys.argv[2], 'rb').read())
    open(sys.argv[3], 'wb').write(data)
    print('wrote %s (%d bytes)' % (sys.argv[3], len(data)))
