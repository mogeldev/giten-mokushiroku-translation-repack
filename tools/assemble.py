#!/usr/bin/env python
"""Assemble the per-language translation files from the batch folders.

  python assemble.py <work dir> <language dir>

Reads the batch outputs (tr*, tr2*, trmisc*, trmisc2*), repairs tag drift in the script
text, splits the result into scripts.json (MS/ID) and tables.json (ET/P/EXE), validates and
prints a coverage report.  Writes only when coverage and validation are complete.
"""
import os, sys, glob, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import batch, tagfix, layout, dedupe


def load(d, patterns):
    out = {}
    for pat in patterns:
        for f in sorted(glob.glob(os.path.join(d, pat))):
            out.update(json.load(open(f, encoding='utf-8')))
    return out


def main(work, lang):
    os.makedirs(lang, exist_ok=True)
    units = json.load(open(os.path.join(work, 'units.json'), encoding='utf-8'))
    misc = json.load(open(os.path.join(work, 'units_misc.json'), encoding='utf-8'))
    script_dirs = [os.path.join(work, d) for d in ('tr', 'tr2', 'tr3', 'tr3b')
                   if os.path.isdir(os.path.join(work, d))]
    tables = load(work, ['trmisc*/b*.json'])
    tables = {k: v for k, v in tables.items() if not k.startswith(('MS', 'ID'))}

    # fill keys that share their Japanese text with a translated key
    scripts_tmp = os.path.join(work, '_scripts_merged.json')
    dedupe.expand(os.path.join(work, 'units.json'), script_dirs, scripts_tmp)
    scripts = json.load(open(scripts_tmp, encoding='utf-8'))

    # menu entries that had to be shortened to fit the choice window
    fix_path = os.path.join(work, 'menu_fix_all.json')
    if os.path.exists(fix_path):
        fixes = json.load(open(fix_path, encoding='utf-8'))
        applied = sum(1 for k, v in fixes.items() if scripts.get(k) != v)
        scripts.update(fixes)
        print('menu fixes applied: %d of %d' % (applied, len(fixes)))

    # readability + tag repair for the script text
    fixed = 0
    spaced = 0
    for k, v in list(scripts.items()):
        if k not in units:
            continue
        src = units[k]['t'] if isinstance(units[k], dict) else units[k]
        sp = layout.fix(v)
        if sp != v:
            scripts[k] = sp
            spaced += 1
        v = scripts[k]
        if [t for t in tagfix.TOK.findall(src) if t not in tagfix.FREE] != \
           [t for t in tagfix.TOK.findall(v) if t not in tagfix.FREE]:
            scripts[k], _, _ = tagfix.repair(src, v)
            fixed += 1

    miss_s = [k for k in units if k not in scripts]
    miss_t = [k for k in misc if k not in tables]
    print('scripts %d/%d, tables %d/%d, spaced %d, repaired %d' %
          (len(scripts), len(units), len(tables), len(misc), spaced, fixed))
    if miss_s:
        print('missing script units, e.g.', miss_s[:5])
    if miss_t:
        print('missing table units, e.g.', miss_t[:5])
    bad = batch.validate_one({k: (units[k]['t'] if isinstance(units[k], dict) else units[k])
                              for k in scripts if k in units},
                             {k: v for k, v in scripts.items() if k in units})
    if bad:
        print('%d validation problems - not writing' % len(bad))
        return 1
    if miss_s or miss_t:
        print('incomplete - keeping the previous files')
        return 2
    json.dump(scripts, open(os.path.join(lang, 'scripts.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=0, sort_keys=True)
    json.dump(tables, open(os.path.join(lang, 'tables.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=0, sort_keys=True)
    maps = os.path.join(work, 'mapnames_en.json')
    if os.path.exists(maps):
        json.dump(json.load(open(maps, encoding='utf-8')),
                  open(os.path.join(lang, 'mapnames.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=0, sort_keys=True)
    print('wrote', lang)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2]))
