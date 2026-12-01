#!/usr/bin/env python
"""Build the translated HD image from a pristine image and the extracted disc.

  python patch_game.py build <pristine HD.hdi> <DDS98 dir> <tr scripts.json> <tr tables.json> <out HD.hdi> [report.txt]

`<tr scripts.json>` covers MS/ID text, `<tr tables.json>` covers ET items/skills, ET names
and P unit names (keys are distinct by prefix).  Only files whose bytes change are written
back, so the image keeps everything else (DOS, boot sector, untouched data files).
"""
import os, sys, shutil, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import progress
import hdi, msfile, etp, etfile, etnames, exefile, mapname, qol, exeform, etclean, etplace, mide


def build(hd, disc, tr_ms, tr_tables, out_hd, report=None, tr_exe=None, tr_maps=None, tr_qol=None, tr_places=None, on_write=None):
    tmp = tempfile.mkdtemp(prefix='patch_')
    try:
        if tr_ms:
            print('scripts: dialogue, menus, story ...', flush=True)
            msfile.apply(disc, tr_ms, os.path.join(tmp, 'ms'))
        if tr_qol:
            qol.apply(os.path.join(tmp, 'ms'), tr_qol, os.path.join(tmp, 'ms'))
        if tr_tables:
            print('tables: items, skills, demons, places ...', flush=True)
            etfile.apply(disc, tr_tables, os.path.join(tmp, 'et'))
            etclean.apply(os.path.join(tmp, 'et'), os.path.join(tmp, 'et'))
            etnames.apply(disc, tr_tables, os.path.join(tmp, 'et'))
            etp.p_apply(disc, tr_tables, os.path.join(tmp, 'et'))
        if tr_exe:
            print('program: menus and status labels in DDS98.EXE ...', flush=True)
            exefile.apply(disc, tr_exe, os.path.join(tmp, 'exe'))
            # ponytail: fixed status/condition labels; a second language needs its own table
            exe = os.path.join(tmp, 'exe', 'DDS98.EXE')
            if os.path.exists(exe):
                exeform.apply(exe, exe)
        if tr_maps:
            mapname.apply(disc, tr_maps, os.path.join(tmp, 'et'))
        if tr_places:
            etplace.apply(disc, tr_places, os.path.join(tmp, 'et'))
        # language-independent fix: MIDI title theme hangs into the game
        print('audio: MIDI driver fix (no hanging title music) ...', flush=True)
        os.makedirs(os.path.join(tmp, 'exe'), exist_ok=True)
        open(os.path.join(tmp, 'exe', 'MIDE.DRV'), 'wb').write(
            mide.patch(open(os.path.join(disc, 'MIDE.DRV'), 'rb').read()))
        changed = []
        for sub in ('ms', 'et', 'exe'):
            d = os.path.join(tmp, sub)
            if not os.path.isdir(d):
                continue
            for fn in sorted(os.listdir(d)):
                new = open(os.path.join(d, fn), 'rb').read()
                oldp = os.path.join(disc, fn)
                old = open(oldp, 'rb').read() if os.path.exists(oldp) else None
                if new != old:
                    changed.append((fn, new, len(old) if old else 0))
        if on_write:
            on_write()
        print('writing %d changed files into a copy of your image ...' % len(changed), flush=True)
        shutil.copyfile(hd, out_hd)
        h = hdi.Fat12(out_hd)
        for fn, data, so in changed:
            h.write('DDS98\\' + fn, data)
        h.save()
        free = len(h.free_clusters()) * h.cluster_bytes
        old_sum = sum(so for _, _, so in changed)
        new_sum = sum(len(d) for _, d, _ in changed)
        lines = ['changed files: %d' % len(changed),
                 'payload bytes: %d -> %d (%+d)' % (old_sum, new_sum, new_sum - old_sum),
                 'free after patch: %d bytes' % free]
        from collections import Counter
        kinds = Counter({'MS': 'scripts', 'ID': 'scripts', 'ET': 'tables', 'P2': 'demon names',
                         'M0': 'maps'}.get(fn[:2], 'program') for fn, _, _ in changed)
        print('changed files: %d (%s)' % (len(changed), ', '.join('%d %s' % (n, k) for k, n in kinds.most_common())))
        print('free space left in the image: %.2f MB' % (free / 1e6))
        for fn, data, so in changed:
            lines.append('  %-12s %7d -> %7d  (%+d)' % (fn, so, len(data), len(data) - so))
            progress.detail(lines[-1])
        text = '\n'.join(lines)
        if report:
            open(report, 'w', encoding='utf-8').write(text + '\n')
        return changed, free
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    if len(sys.argv) < 7 or sys.argv[1] != 'build':
        raise SystemExit(__doc__)
    build(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6],
          sys.argv[7] if len(sys.argv) > 7 and sys.argv[7] else None,
          sys.argv[8] if len(sys.argv) > 8 and sys.argv[8] else None,
          sys.argv[9] if len(sys.argv) > 9 and sys.argv[9] else None,
          sys.argv[10] if len(sys.argv) > 10 and sys.argv[10] else None,
          sys.argv[11] if len(sys.argv) > 11 and sys.argv[11] else None)
