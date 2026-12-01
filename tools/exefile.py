#!/usr/bin/env python
"""DDS98.EXE UI strings.

The root image holds NUL-terminated strings addressed by DS offsets.  A string may be
extended into the zero padding that follows it, up to the next non-zero byte; that run of
zeros is its slot.  Only the root image is patched (file offset = MZ header size + image
offset).

  python exefile.py check <DDS98 dir> <tr.json>
  python exefile.py apply <DDS98 dir> <tr.json> <out dir>
  python exefile.py list  <DDS98 dir> [prefix_hex]
"""
import os, sys, json, struct


def image(D):
    raw = open(os.path.join(D, 'DDS98.EXE'), 'rb').read()
    hdr = struct.unpack_from('<H', raw, 8)[0] * 16
    return raw, hdr, raw[hdr:]


def slot_at(img, off):
    """-> (old text, bytes available) for the string at image offset off."""
    end = img.index(0, off)
    slot = end
    while slot < len(img) and img[slot] == 0:
        slot += 1
    return img[off:end].decode('cp932', 'replace'), slot - off - 1


def check(D, tr_json):
    tr = json.load(open(tr_json, encoding='utf-8'))
    _, _, img = image(D)
    bad = 0
    for k, v in sorted(tr.items()):
        off = int(k.split(':')[1], 16)
        old, slot = slot_at(img, off)
        b = v.encode('ascii', 'replace')
        flag = ''
        if len(b) > slot:
            flag = '  TOO LONG (%d > %d)' % (len(b), slot)
            bad += 1
        if any(ord(c) > 126 for c in v):
            flag += '  NON-ASCII'
            bad += 1
        print('%s slot=%3d %r -> %r%s' % (k, slot, old, v, flag))
    print('%d problems' % bad)
    return bad


def apply(D, tr_json, outdir):
    tr = json.load(open(tr_json, encoding='utf-8'))
    os.makedirs(outdir, exist_ok=True)
    raw, hdr, img = image(D)
    raw = bytearray(raw)
    for k, v in sorted(tr.items()):
        off = int(k.split(':')[1], 16)
        old, slot = slot_at(img, off)
        b = v.encode('ascii')
        assert len(b) <= slot, '%s: %d > %d (%r)' % (k, len(b), slot, old)
        raw[hdr + off:hdr + off + slot + 1] = b + b'\0' * (slot + 1 - len(b))
    open(os.path.join(outdir, 'DDS98.EXE'), 'wb').write(raw)
    print('patched %d EXE strings' % len(tr))


def list_strings(D, prefix=''):
    _, _, img = image(D)
    off = 0
    lo = int(prefix, 16) if prefix else 0
    hi = lo + 0x2000 if prefix else len(img)
    while off < hi:
        try:
            end = img.index(0, off)
        except ValueError:
            break
        if end > off and off >= lo:
            t = img[off:end].decode('cp932', 'replace')
            if t and any(ord(c) > 126 for c in t):
                print('%05x slot=%3d %r' % (off, slot_at(img, off)[1], t))
        off = end + 1


if __name__ == '__main__':
    if sys.argv[1] == 'check':
        sys.exit(1 if check(sys.argv[2], sys.argv[3]) else 0)
    elif sys.argv[1] == 'apply':
        apply(sys.argv[2], sys.argv[3], sys.argv[4])
    elif sys.argv[1] == 'list':
        list_strings(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else '')
    else:
        raise SystemExit(__doc__)
