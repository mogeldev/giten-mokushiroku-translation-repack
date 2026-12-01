#!/usr/bin/env python
"""Boot-floppy fix: drop the MIDI driver line from CONFIG.SYS.

The game loads MIDE.DRV (MIDI) and NMUSE.DRV (FM).  With MIDI the title theme keeps
ringing into the game (the driver stops its sequencer without sending note-offs), so the
packaged floppy runs FM only.  The text is compared after decoding, the file is rewritten
in the FDI's FAT12 (same volume, one sector per cluster).

  python fdconfig.py apply <in.fdi> <out.fdi> [--driver MIDE.DRV]
"""
import os, sys, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hdi


def patch(in_fdi, out_fdi, driver='MIDE.DRV'):
    shutil.copyfile(in_fdi, out_fdi)
    h = hdi.Fat12(out_fdi)
    cfg = h.read('CONFIG.SYS').decode('cp932')
    lines = cfg.split('\r\n')
    kept = [l for l in lines if driver.upper() not in l.upper()]
    if len(kept) == len(lines):
        print('CONFIG.SYS already without %s' % driver)
        return False
    h.write('CONFIG.SYS', '\r\n'.join(kept).encode('cp932'))
    h.save()
    back = h.read('CONFIG.SYS').decode('cp932')
    assert driver.upper() not in back.upper()
    print('CONFIG.SYS: %d line(s) with %s removed' % (len(lines) - len(kept), driver))
    return True


if __name__ == '__main__':
    if len(sys.argv) < 4 or sys.argv[1] != 'apply':
        raise SystemExit(__doc__)
    drv = sys.argv[4] if len(sys.argv) > 4 else 'MIDE.DRV'
    patch(sys.argv[2], sys.argv[3], drv)
