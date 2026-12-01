#!/usr/bin/env python
"""FAT12 access to the PC-98 hard-disk image of Giten Megami Tensei (HDI).

Usage:
    python -I -X utf8 hdi.py <image.hdi> list [dir]
    python -I -X utf8 hdi.py <image.hdi> read <DOS path> <host file>
    python -I -X utf8 hdi.py <image.hdi> write <DOS path> <host file>
    python -I -X utf8 hdi.py <image.hdi> selftest

The image is a raw 1024-byte-sector PC-98 disk whose FAT12 partition starts where
the boot sector with volume label GITEN sits (0xD600 in this dump).  Files are
written in place: the existing cluster chain is reused, extra clusters are
allocated from the free table; the directory entry size and both FAT copies are
updated.  Copyright-free: writes only files the caller names.
"""
import sys, os, struct

BPS_CHOICES = (512, 1024, 2048, 4096)


def _u16(b, o):
    return struct.unpack_from('<H', b, o)[0]


def _u32(b, o):
    return struct.unpack_from('<I', b, o)[0]


class Fat12:
    def __init__(self, path):
        self.path = path
        self.raw = bytearray(open(path, 'rb').read())
        self._find_boot()
        self._parse_bpb()

    # ---------------------------------------------------------------- geometry
    def _find_boot(self):
        d = self.raw
        best = None
        for cand in [m for m in range(len(d)) if d.startswith(b'FAT12   ', m)]:
            b = cand - 54                      # 0x36 = filesystem-type field
            if b < 0 or _u16(d, b + 11) not in BPS_CHOICES:
                continue
            label = bytes(d[b + 43:b + 54]).strip()
            if label not in (b'GITEN', b'NO NAME') and not d[b + 3:b + 11].startswith(b'NEC'):
                continue
            # a real FAT starts with the media byte in its first entry
            if d[b + 21] not in (0xF0, 0xF8, 0xF9, 0xFA, 0xFB, 0xFC, 0xFD, 0xFE, 0xFF):
                continue
            if best is None or b < best:
                best = b
        if best is None:
            raise RuntimeError('no FAT12 boot sector found')
        self.boot = best

    def _parse_bpb(self):
        b = self.boot
        self.bps = _u16(self.raw, b + 11)
        self.spc = self.raw[b + 13]
        self.res = _u16(self.raw, b + 14)
        self.nfats = self.raw[b + 16]
        self.rootents = _u16(self.raw, b + 17)
        self.totsec = _u16(self.raw, b + 19) or _u32(self.raw, b + 32)
        self.fatsec = _u16(self.raw, b + 22)
        self.cluster_bytes = self.spc * self.bps
        self.fat = b + self.res * self.bps
        self.root = self.fat + self.nfats * self.fatsec * self.bps
        self.data = self.root + self.rootents * 32
        self.nclusters = (self.totsec - self.res - self.nfats * self.fatsec
                          - self.rootents * 32 // self.bps) // self.spc

    # ---------------------------------------------------------------- FAT12
    def _fat_get(self, fatbase, n):
        off = n * 3 // 2
        v = self.raw[fatbase + off] | (self.raw[fatbase + off + 1] << 8)
        return v >> 4 if n & 1 else v & 0xFFF

    def _fat_set(self, fatbase, n, val):
        off = n * 3 // 2
        cur = self.raw[fatbase + off] | (self.raw[fatbase + off + 1] << 8)
        if n & 1:
            cur = (cur & 0x000F) | ((val & 0xFFF) << 4)
        else:
            cur = (cur & 0xF000) | (val & 0xFFF)
        self.raw[fatbase + off] = cur & 0xFF
        self.raw[fatbase + off + 1] = cur >> 8

    def _set_cluster(self, n, val):
        for i in range(self.nfats):
            self._fat_set(self.fat + i * self.fatsec * self.bps, n, val)

    def chain(self, start):
        out, n = [], start
        while 2 <= n < 0xFF8:
            out.append(n)
            n = self._fat_get(self.fat, n)
            if len(out) > self.nclusters + 2:
                raise RuntimeError('FAT loop at cluster %d' % start)
        return out

    def free_clusters(self):
        return [n for n in range(2, self.nclusters + 2) if self._fat_get(self.fat, n) == 0]

    # ---------------------------------------------------------------- dirs
    def _entries(self, start, size):
        """(name, attr, cluster, size, entry_off, dir_cluster) for a directory."""
        if start == 0:
            raw = bytes(self.raw[self.root:self.root + self.rootents * 32])
            clus = [None] * (len(raw) // 32)
            spans = [(self.root, len(raw))]
        else:
            clus = self.chain(start)
            raw = b''.join(bytes(self.raw[self.data + (c - 2) * self.cluster_bytes:
                                            self.data + (c - 1) * self.cluster_bytes]) for c in clus)
            spans = None
        out = []
        for i in range(0, len(raw), 32):
            e = raw[i:i + 32]
            if e[0] == 0x00:
                break
            if e[0] == 0xE5 or e[11] == 0x0F:
                continue
            name = e[0:8].decode('ascii', 'replace').rstrip()
            ext = e[8:11].decode('ascii', 'replace').rstrip()
            if name in ('.', '..'):
                continue
            full = name + ('.' + ext if ext else '')
            if spans:
                off = spans[0][0] + i
            else:
                ci, co = divmod(i, self.cluster_bytes)
                off = self.data + (clus[ci] - 2) * self.cluster_bytes + co
            out.append((full, e[11], _u16(e, 26), _u32(e, 28), off, start))
        return out

    def lookup(self, dos_path):
        parts = [p for p in dos_path.replace('/', '\\').split('\\') if p]
        start, size = 0, 0
        for p in parts:
            found = None
            for name, attr, clus, sz, off, dclus in self._entries(start, size):
                if name.upper() == p.upper():
                    found = (attr, clus, sz, off)
                    break
            if not found:
                raise FileNotFoundError(dos_path)
            attr, start, size, entry_off = found
        return entry_off, start, size, attr

    def listdir(self, dos_path=''):
        entry_off, start, size, attr = self.lookup(dos_path) if dos_path else (0, 0, 0, 0x10)
        return [(n, a, s) for n, a, c, s, o, d in self._entries(start, size)]

    # ---------------------------------------------------------------- files
    def read(self, dos_path):
        entry_off, start, size, attr = self.lookup(dos_path)
        if size == 0:
            return b''
        data = b''.join(bytes(self.raw[self.data + (c - 2) * self.cluster_bytes:
                                       self.data + (c - 1) * self.cluster_bytes])
                        for c in self.chain(start))
        return data[:size]

    def write(self, dos_path, data):
        """Overwrite a file in place, allocating clusters as needed."""
        entry_off, start, size, attr = self.lookup(dos_path)
        need = max(1, (len(data) + self.cluster_bytes - 1) // self.cluster_bytes)
        have = self.chain(start) if start else []
        if len(have) < need:
            free = self.free_clusters()
            if len(free) < need - len(have):
                raise RuntimeError('disk full: need %d more clusters, %d free'
                                   % (need - len(have), len(free)))
            new = free[:need - len(have)]
            if have:
                self._set_cluster(have[-1], new[0])
            else:
                struct.pack_into('<H', self.raw, entry_off + 26, new[0])
            have = have + new
        # free any tail beyond the used clusters
        for c in have[need:]:
            self._set_cluster(c, 0)
        have = have[:need]
        for i, c in enumerate(have):
            self._set_cluster(c, have[i + 1] if i + 1 < len(have) else 0xFFF)
        for i, c in enumerate(have):
            chunk = data[i * self.cluster_bytes:(i + 1) * self.cluster_bytes]
            base = self.data + (c - 2) * self.cluster_bytes
            self.raw[base:base + len(chunk)] = chunk
            if len(chunk) < self.cluster_bytes:      # deterministic tail padding
                self.raw[base + len(chunk):base + self.cluster_bytes] = b'\0' * (self.cluster_bytes - len(chunk))
        struct.pack_into('<I', self.raw, entry_off + 28, len(data))

    def save(self, path=None):
        open(path or self.path, 'wb').write(self.raw)


def main(argv):
    h = Fat12(argv[1])
    cmd = argv[2]
    if cmd == 'list':
        for name, attr, size in h.listdir(argv[3] if len(argv) > 3 else ''):
            print('%-13s %s %s' % (name, 'DIR' if attr & 0x10 else '   ', size if not attr & 0x10 else ''))
    elif cmd == 'read':
        open(argv[4], 'wb').write(h.read(argv[3]))
    elif cmd == 'write':
        h.write(argv[3], open(argv[4], 'rb').read())
        h.save()
    elif cmd == 'unpack':
        src, dst = argv[3], argv[4]
        os.makedirs(dst, exist_ok=True)
        n = 0
        for name, attr, size in h.listdir(src):
            p = os.path.join(dst, name)
            if attr & 0x10:
                print('skip dir', name)
                continue
            open(p, 'wb').write(h.read(src.replace('/', '\\').rstrip('\\') + '\\' + name) if src else name)
            n += 1
        print('unpacked %d files to %s' % (n, dst))
    elif cmd == 'selftest':
        files = h.listdir('DDS98')
        assert len(files) > 1400, len(files)
        d = h.read('DDS98\\MS0017.BIN')
        import hashlib
        assert hashlib.md5(d).hexdigest().upper() == 'CEE48F875028FB5676AE9E485868E690', hashlib.md5(d).hexdigest()
        # round trip: rewrite identical bytes -> same file
        h.write('DDS98\\MS0017.BIN', d)
        assert h.read('DDS98\\MS0017.BIN') == d
        print('hdi selftest ok: %d files in DDS98, MS0017 %d bytes, %d free clusters'
              % (len(files), len(d), len(h.free_clusters())))
    else:
        raise SystemExit('unknown command %s' % cmd)


if __name__ == '__main__':
    main(sys.argv)
