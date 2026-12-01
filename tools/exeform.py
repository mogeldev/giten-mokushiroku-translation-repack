#!/usr/bin/env python
"""Translate the fixed-width status/battle strings inside DDS98.EXE.

The status screen labels, conditions and a few printf formats live in one block of
NUL-terminated Shift-JIS strings addressed by DS immediates outside the overlay area
(file ~0x4EC70-0x4F0A0).  Each string sits in a small field padded with NULs, so English has
to fit the space between the string start and the next used byte.

  python exeform.py check <DDS98.EXE>
  python exeform.py apply <in.EXE> <out.EXE>
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import progress

TABLE = [
    ('直  感', 'INTUIT'),
    ('魔  力', 'MAGIC'),
    ('知  力', 'INTEL'),
    ('加  護', 'GUARD'),
    ('強  さ', 'POWER'),
    ('体  力', 'STAMIN'),
    ('魅  力', 'CHARM'),
    ('命  運', 'LUCK'),
    ('所持アイテム %1d/8', 'Items %1d/8'),
    ('最高レベルです', 'Max level'),
    ('仲魔 %5d／%2d', 'Allies %5d/%d'),
    (' HP  %4d／%4d', ' HP  %4d/%4d'),
]

# strings that only exist once in the file; searching keeps the tool robust against
# small layout differences between dumps
def find(data, jp, start=0, end=None):
    """Locate the field.  Short names also occur inside longer ones (毒 inside 猛毒), so for
    those we require a plausible condition index byte in front of the string."""
    b = jp.encode('cp932')
    if end is None:
        end = len(data)
    guard = len(b) <= 6
    i = data.find(b, start, end)
    while i >= 0:
        if not guard or data[i - 1] < 0x30:
            return i
        i = data.find(b, i + 1, end)
    return -1


def plan(data):
    """-> [(offset, width, jp, en)] or raises on a mismatch"""
    out = []
    for jp, en in TABLE:
        off = find(data, jp)
        if off < 0:
            progress.detail('  skip (already converted): %r' % jp)
            continue
        end = off + len(jp.encode('cp932'))
        while end < len(data) and data[end] == 0:
            end += 1
        width = end - off
        if len(en) >= width:
            raise SystemExit('%r (%d) does not fit %r (width %d)' % (en, len(en), jp, width))
        out.append((off, width, jp, en))
    return out


def apply(in_exe, out_exe):
    data = bytearray(open(in_exe, 'rb').read())
    for off, width, jp, en in plan(data):
        data[off:off + width] = en.encode('ascii') + b'\0' * (width - len(en))
    open(out_exe, 'wb').write(bytes(data))
    print('patched %d strings in %s' % (len(TABLE), os.path.basename(out_exe)))


def check(exe):
    data = open(exe, 'rb').read()
    for off, width, jp, en in plan(data):
        print('%06x w=%-2d %-26s -> %s' % (off, width, jp, en))
    print('%d fields checked' % len(TABLE))


if __name__ == '__main__':
    if sys.argv[1] == 'apply':
        apply(sys.argv[2], sys.argv[3])
    else:
        check(sys.argv[2])
