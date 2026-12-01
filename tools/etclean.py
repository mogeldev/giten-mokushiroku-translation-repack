#!/usr/bin/env python
"""Blank leftover Japanese suffixes in ET tables.

Some ET0004 records keep a second string after the description (the verb tail of the
original sentence, e.g. "…防御力を上げる" stored as desc + "げる").  Translating the
description leaves that tail behind, so the skill screen shows "...defenseげる".
The tail is emptied here (first byte set to NUL); the English description already reads
complete without it.

  python etclean.py <DDS98 dir> <out dir>
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import etfile, gmt_container as G

BLANK = {
    0x04: ['げる', 'する', 'ない'],
}


def apply(D, outdir):
    os.makedirs(outdir, exist_ok=True)
    for fid, items in BLANK.items():
        name = 'ET%04X' % fid
        path = os.path.join(D, name + '.BIN')
        ch = bytearray(G.decode(open(path, 'rb').read(), 'ET', fid)[0])
        n = 0
        for s in items:
            b = s.encode('cp932')
            i = ch.find(b)
            while i >= 0:
                ch[i] = 0
                n += 1
                i = ch.find(b, i + 1)
        open(os.path.join(outdir, name + '.BIN'), 'wb').write(etfile.encode([bytes(ch)], fid))
        print('etclean: %s %d suffix(es) blanked' % (name, n))


if __name__ == '__main__':
    apply(sys.argv[1], sys.argv[2])
