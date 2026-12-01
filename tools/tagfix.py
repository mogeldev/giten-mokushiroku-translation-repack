#!/usr/bin/env python
"""Repair tag drift in a translation file.

Machine translators occasionally drop or invent a tag ({wait:1,1}, {narr}, {name} ...).  The
patcher refuses such a run and leaves it Japanese, so this pass re-aligns the translation
with the source tag sequence: tags the translation lost are inserted back (with no text
around them), tags it invented are dropped.  Text is never lost.

  python tagfix.py <units.json> <tr.json> [--write]
"""
import sys, json, re

TOK = re.compile(r'\{([^{}]*)\}')
FREE = {'n', 'page'}


def tokens(s):
    out, p = [], 0
    for m in TOK.finditer(s):
        if m.start() > p:
            out.append(('t', s[p:m.start()]))
        out.append(('g', m.group(1)))
        p = m.end()
    if p < len(s):
        out.append(('t', s[p:]))
    return out


def repair(src, dst):
    """-> (fixed, dropped, inserted)"""
    src_tags = [t for t in TOK.findall(src) if t not in FREE]
    dst_tok = tokens(dst)
    out = []
    si = 0
    inserted = dropped = 0
    for kind, val in dst_tok:
        if kind == 't':
            out.append(val)
            continue
        if val in FREE:
            out.append('{' + val + '}')
            continue
        if si < len(src_tags) and val == src_tags[si]:
            out.append('{' + val + '}')
            si += 1
            continue
        # the translation invented a tag: drop it
        dropped += 1
    while si < len(src_tags):
        out.append('{' + src_tags[si] + '}')
        inserted += 1
        si += 1
    return ''.join(out), dropped, inserted


def main(units_path, tr_path, write):
    units = json.load(open(units_path, encoding='utf-8'))
    tr = json.load(open(tr_path, encoding='utf-8'))
    fixed = 0
    for k, v in list(tr.items()):
        if k not in units:
            continue
        src = units[k]['t'] if isinstance(units[k], dict) else units[k]
        if [t for t in TOK.findall(src) if t not in FREE] == [t for t in TOK.findall(v) if t not in FREE]:
            continue
        new, dropped, inserted = repair(src, v)
        tr[k] = new
        fixed += 1
        print('%-28s dropped %d, inserted %d' % (k, dropped, inserted))
    print('%d units repaired' % fixed)
    if write and fixed:
        json.dump(tr, open(tr_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
        print('written', tr_path)
    return fixed


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], '--write' in sys.argv)
