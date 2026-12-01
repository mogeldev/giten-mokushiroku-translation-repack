#!/usr/bin/env python
"""Readability pass: put a space where a zero-width tag touches a word.

The Japanese source has no spaces around speaker/name tags ({name}...{/name}, {str:...}),
so a literal translation renders as "Emi:And that is..." / "toTakeminakata".  The tags print
text, so a space is needed on the side that abuts a word.  Tags that only switch modes
({narr}, {wait:..}, {n}, {page}, {color} ...) are left alone.

  python layout.py <tr.json> [--write]
"""
import sys, json, re

TOKEN = re.compile(r'\{([^{}]*)\}')


OPENERS = {'name', 'chr'}          # switch a text mode on; the following text is styled
CLOSERS = {'/name', '/chr'}        # switch it off again


def prints(tag):
    return tag.startswith('str:') or tag.startswith('num:') or tag.startswith('gaiji:')


def needs_space_before(tag):
    return tag in CLOSERS or prints(tag) or tag in OPENERS and False


def needs_space_after(tag):
    return tag in CLOSERS or prints(tag)


TEXTISH = OPENERS | CLOSERS | {'str', 'num', 'gaiji'}


def textish(tag):
    head = tag.split(':')[0]
    return head in TEXTISH


def fix(s):
    out = []
    pos = 0
    pieces = []
    for m in TOKEN.finditer(s):
        if m.start() > pos:
            pieces.append(('t', s[pos:m.start()]))
        pieces.append(('g', m.group(1)))
        pos = m.end()
    if pos < len(s):
        pieces.append(('t', s[pos:]))
    for i, (kind, val) in enumerate(pieces):
        if kind == 't':
            out.append(val)
            continue
        prev = pieces[i - 1] if i else None
        nxt = pieces[i + 1] if i + 1 < len(pieces) else None
        if needs_space_before(val):
            if prev and prev[0] == 't' and prev[1] and (prev[1][-1].isalnum() or prev[1][-1] in ')]'):
                if not out or not out[-1].endswith(' '):
                    out.append(' ')
        out.append('{' + val + '}')
        if needs_space_after(val):
            if nxt and nxt[0] == 't' and nxt[1] and nxt[1][0].isalnum():
                out.append(' ')
    # two text-carrying tags glued together ({/name}{str:...}) also need a separator
    joined = ''.join(out)
    joined = re.sub(r'(\{(?:name|/name|chr|/chr|str:[^{}]*|num:[^{}]*|gaiji:[^{}]*)\})'
                    r'(?=\{(?:name|/name|chr|/chr|str:[^{}]*|num:[^{}]*|gaiji:[^{}]*)\})',
                    r'\1 ', joined)
    return re.sub(r'  +', ' ', joined)


def main(path, write):
    tr = json.load(open(path, encoding='utf-8'))
    changed = 0
    for k, v in tr.items():
        n = fix(v)
        if n != v:
            tr[k] = n
            changed += 1
    print('%d of %d strings changed' % (changed, len(tr)))
    for k in list(tr)[:3]:
        print(' ', tr[k][:80])
    if write:
        json.dump(tr, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
        print('written', path)
    return changed


if __name__ == '__main__':
    main(sys.argv[1], '--write' in sys.argv)
