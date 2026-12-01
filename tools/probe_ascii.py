#!/usr/bin/env python
"""Feasibility probe: replace one literal SJIS sentence in MS0017 with ASCII of the
same byte length, in place. Same byte count -> no record, chunk or FAT size change.
usage: python probe_ascii.py <image.hdi> "<old sjis>" "<new ascii>"
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hdi


def decode_ms(data):
    n = int.from_bytes(data[0:2], 'little')
    c = data[2:2 + n]
    k = (n & 0xFF) ^ (n >> 8)
    out = bytearray(len(c))
    for i, b in enumerate(c):
        out[i] = b ^ k
        k = b
    return bytes(out)


def encode_ms(chunk):
    n = len(chunk)
    k = (n & 0xFF) ^ (n >> 8)
    out = bytearray()
    for b in chunk:
        out.append(b ^ k)
        k = out[-1]
    return len(chunk).to_bytes(2, 'little') + bytes(out)


def main(img, old, new):
    h = hdi.Fat12(img)
    data = h.read('DDS98\\MS0017.BIN')
    chunk = decode_ms(data)
    ob = old.encode('cp932')
    nb = new.encode('ascii')[:len(ob)].ljust(len(ob), b' ')
    assert len(ob) == len(nb)
    at = chunk.find(ob)
    assert at >= 0, 'sentence not found'
    print('found at chunk offset 0x%x, %d bytes: %r -> %r' % (at, len(ob), old, nb))
    chunk2 = chunk[:at] + nb + chunk[at + len(ob):]
    assert len(chunk2) == len(chunk)
    out = encode_ms(chunk2)
    assert len(out) == len(data)
    h.write('DDS98\\MS0017.BIN', out)
    h.save()
    print('patched %s (%d bytes)' % (img, len(out)))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3])
