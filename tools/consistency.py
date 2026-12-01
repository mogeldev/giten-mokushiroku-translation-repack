#!/usr/bin/env python
"""Quality scan for translated runs: glossary adherence and suspicious lengths.

  python consistency.py <units.json> <tr.json> [--glossary <file>] [--limit N]

For every unit whose Japanese source contains a glossary term, the translation should
contain the mapped English term (case-insensitive, first word).  Also flags lines whose
length ratio is far off, which usually means a dropped or hallucinated sentence.
"""
import sys, json, re, os

DEFAULT_GLOSSARY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'glossary.md')


def load_glossary(path, sections=('Characters', 'Places')):
    """Only proper nouns by default: common terms legitimately get synonyms."""
    pairs = []
    section = None
    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if line.startswith('##'):
            section = line.lstrip('#').strip()
            continue
        if not line or line.startswith('#'):
            continue
        if section not in sections:
            continue
        for m in re.finditer(r'([^\s=·]+)\s*=\s*([^·\n]+)', line):
            jp, en = m.group(1).strip(), m.group(2).strip()
            if not jp or not en:
                continue
            if len(jp) < 1 or len(jp) > 8:
                continue
            pairs.append((jp, en.split('/')[0].split('(')[0].strip()))
    # longest first so 初台シェルター wins over 初台
    pairs.sort(key=lambda p: -len(p[0]))
    return pairs


def main(units_path, tr_path, glossary=DEFAULT_GLOSSARY, limit=40):
    units = json.load(open(units_path, encoding='utf-8'))
    tr = json.load(open(tr_path, encoding='utf-8'))
    pairs = load_glossary(glossary)
    missing, ratio = [], []
    checked = 0
    for k, v in tr.items():
        if k not in units:
            continue
        src = units[k]['t'] if isinstance(units[k], dict) else units[k]
        checked += 1
        for jp, en in pairs:
            if jp in src:
                first = re.split(r'[\s-]', en)[0].lower()
                if first and first not in v.lower():
                    missing.append((k, jp, en, v[:70]))
                break
        plain_src = len(re.sub(r'\{[^}]*\}', '', src))
        plain_tr = len(re.sub(r'\{[^}]*\}', '', v))
        if plain_src >= 20 and (plain_tr < plain_src * 0.35 or plain_tr > plain_src * 2.2):
            ratio.append((k, plain_src, plain_tr))
    print('checked %d units against %d glossary terms' % (checked, len(pairs)))
    print('glossary misses: %d' % len(missing))
    for k, jp, en, v in missing[:limit]:
        print('  %-28s %s -> %-12s | %s' % (k, jp, en, v))
    print('length outliers: %d' % len(ratio))
    for k, a, b in ratio[:limit]:
        print('  %-28s jp %3d en %3d' % (k, a, b))
    return len(missing) + len(ratio)


if __name__ == '__main__':
    args = sys.argv[1:]
    g = DEFAULT_GLOSSARY
    if '--glossary' in args:
        i = args.index('--glossary'); g = args[i + 1]; del args[i:i + 2]
    sys.exit(1 if main(args[0], args[1], g) else 0)
