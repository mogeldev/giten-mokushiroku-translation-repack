#!/usr/bin/env python
"""One-shot patcher used by the launcher and apply.bat.

  python patcher.py --hd <HD.hdi> --lang <dir> [--out <patched.hdi>] [--force]

`--lang` is a translation folder (translation/en) holding scripts.json / tables.json /
exe.json; missing files simply leave that part of the game untouched.  The image is
unpacked to work/disc (cached) and only changed files are written into the output copy.
"""
import os, sys, json, hashlib, argparse, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hdi, patch_game, fdconfig


def unpack(hd, disc, force=False):
    stamp = os.path.join(disc, '.unpacked')
    sig = hashlib.md5(open(hd, 'rb').read(1 << 20) + str(os.path.getsize(hd)).encode()).hexdigest()
    if not force and os.path.exists(stamp) and open(stamp, encoding='utf-8').read() == sig:
        return disc
    os.makedirs(disc, exist_ok=True)
    h = hdi.Fat12(hd)
    for name, attr, size in h.listdir('DDS98'):
        if attr & 0x10:
            continue
        open(os.path.join(disc, name), 'wb').write(h.read('DDS98\\' + name))
    open(stamp, 'w', encoding='utf-8').write(sig)
    return disc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--hd', required=True)
    ap.add_argument('--lang', required=True)
    ap.add_argument('--out', default=None)
    ap.add_argument('--work', default=None)
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--fd', default=None)
    ap.add_argument('--fm-only', action='store_true', help='drop the MIDI driver from the boot floppy')
    ap.add_argument('--out-fd', default=None)
    ap.add_argument('--verbose', action='store_true', help='also print per-record rebuild details')
    a = ap.parse_args()
    import progress
    progress.VERBOSE = a.verbose

    lang = os.path.abspath(a.lang)
    meta = {}
    mp = os.path.join(lang, 'meta.json')
    if os.path.exists(mp):
        meta = json.load(open(mp, encoding='utf-8'))
    code = meta.get('code') or os.path.basename(lang)
    work = a.work or os.path.join(os.path.dirname(HERE), 'work')
    # a language may ship an existing translation as base.bps: its text wins, ours fills gaps
    # meta.json "base": another language folder whose base.bps is shared (keeps one copy)
    base_patch = os.path.join(lang, '..', meta['base'], 'base.bps') if meta.get('base') else os.path.join(lang, 'base.bps')
    has_base = os.path.exists(base_patch)
    progress.plan((['Reading your HD image', 'Applying the fan translation', 'Merging translations']
                   if has_base else ['Reading your HD image'])
                  + ['Checking menus and scripts', 'Rebuilding game files', 'Writing the patched image'])
    progress.step('Reading your HD image')
    print('HD image: %s (%.1f MB)' % (a.hd, os.path.getsize(a.hd) / 1e6))
    if has_base:
        import bps, fanbase
        orig_disc = unpack(a.hd, os.path.join(work, 'disc'), a.force)
        print('  %d game files unpacked' % len([f for f in os.listdir(orig_disc) if not f.startswith('.')]))
        progress.step('Applying the fan translation')
        base_hd = os.path.join(work, 'base.hdi')
        open(base_hd, 'wb').write(bps.apply(open(base_patch, 'rb').read(), open(a.hd, 'rb').read()))
        print('applied %s (checksums ok)' % os.path.basename(base_patch))
        credits = os.path.join(lang, 'CREDITS.md')
        if os.path.exists(credits):
            line = next((l for l in open(credits, encoding='utf-8') if l.startswith('## ')), '')
            print('  credit: ' + line[3:].strip())
        a.hd = base_hd
        disc = unpack(base_hd, os.path.join(work, 'disc_base'), True)
        progress.step('Merging translations')
        merged = os.path.join(work, 'lang_merged')
        fanbase.prepare(orig_disc, disc, lang, merged, os.path.join(lang, 'base_fixes.json'))
        lang = merged
    else:
        disc = unpack(a.hd, os.path.join(work, 'disc'), a.force)
        print('  %d game files unpacked' % len([f for f in os.listdir(disc) if not f.startswith('.')]))

    def tr(name):
        p = os.path.join(lang, name)
        return p if os.path.exists(p) else ''

    out = a.out or os.path.join(os.path.dirname(HERE), 'out', 'Giten Megami Tensei HD (%s).hdi' % code)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    scripts = tr('scripts.json')
    progress.step('Checking menus and scripts')
    if scripts:
        import menucheck
        print('checking menu entries ...')
        if menucheck.main(disc, scripts, limit=5):
            print('menu check failed (entries wrap in the choice window) - aborting')
            return 1
        import mscheck
        print('checking rebuilt scripts ...')
        if mscheck.main(disc, scripts):
            print('script structure check failed - aborting')
            return 1
    progress.step('Rebuilding game files')
    patch_game.build(a.hd, disc, scripts, tr('tables.json'), out, None, tr('exe.json'), tr('mapnames.json'), tr('qol.json'), tr('places.json'),
                     on_write=lambda: progress.step('Writing the patched image'))
    if a.fd and a.out_fd:
        os.makedirs(os.path.dirname(os.path.abspath(a.out_fd)), exist_ok=True)
        if a.fm_only:
            fdconfig.patch(a.fd, a.out_fd)
        else:
            shutil.copyfile(a.fd, a.out_fd)     # MIDI stays on: MIDE.DRV is fixed in the HD image
        print('OUT_FD=%s' % a.out_fd)
    print('OUT=%s' % out)
    progress.done()
    return 0


if __name__ == '__main__':
    sys.exit(main())
