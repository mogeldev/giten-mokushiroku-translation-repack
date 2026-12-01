#!/usr/bin/env python
"""Structural check for a rebuilt MS/ID translation: every relative jump must land on an
instruction boundary of the rebuilt chunk, and the record table must stay consistent.

  python mscheck.py <DDS98 dir> <tr.json> <out dir>
"""
import os, sys, json, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import msfile


def check_file(path, tr, stem, patched):
    """-> list of problems for one file."""
    problems = []
    raw = open(path, 'rb').read()
    pre, fid = msfile.parse_name(path)
    chunks_in = msfile.G.decode(raw, pre, fid)
    chunks_out = msfile.G.decode(patched, pre, fid)
    if len(chunks_in) != len(chunks_out):
        return ['%s: chunk count %d -> %d' % (stem, len(chunks_in), len(chunks_out))]
    for ci, (ci_in, ci_out) in enumerate(zip(chunks_in, chunks_out)):
        recs_in = msfile.parse_chunk(ci_in)
        recs_out = msfile.parse_chunk(ci_out)
        if len(recs_in) != len(recs_out):
            problems.append('%s c%d: record count %d -> %d' % (stem, ci, len(recs_in), len(recs_out)))
            continue
        for ri, (a, b) in enumerate(zip(recs_in, recs_out)):
            if a.rid != b.rid:
                problems.append('%s c%d r%02x: id changed to %02x' % (stem, ci, a.rid, b.rid))
            # data records (tables) decode as bogus jumps even in the original: skip them
            try:
                orig_items, orig_jumps = msfile.items_of(a)
                starts0 = {it[0] for it in orig_items} | {len(a.payload)}
                bad0 = any(not (0 <= a.off + j <= len(ci_in)) or
                           (a.off <= a.off + j < a.off + len(a.payload) and (j) not in starts0)
                           for _, j in orig_jumps)
                if bad0:
                    continue
            except Exception:
                continue        # the original itself is not decodable: nothing to compare
            try:
                items, jumps = msfile.items_of(b)
            except Exception as e:
                problems.append('%s c%d r%02x: rebuild does not decode: %s' % (stem, ci, b.rid, e))
                continue
            starts = {it[0] for it in items} | {len(b.payload)}
            chunk_len = len(ci_out)
            for w0, tgt in jumps:
                t = b.off + tgt
                if t < 0 or t > chunk_len:
                    problems.append('%s c%d r%02x: jump target %d outside chunk (%d)'
                                    % (stem, ci, b.rid, t, chunk_len))
                elif b.off <= t < b.off + len(b.payload) and (t - b.off) not in starts:
                    problems.append('%s c%d r%02x: jump lands mid-instruction at +%x'
                                    % (stem, ci, b.rid, t - b.off))
    return problems


def main(D, tr_json, outdir=''):
    tr = json.load(open(tr_json, encoding='utf-8'))
    W = msfile.S.World(D)
    problems = []
    files = 0
    for path in msfile.script_files(D):
        stem = os.path.basename(path).rsplit('.', 1)[0].upper()
        if not any(k.startswith(stem + ':') for k in tr):
            continue
        pre, fid = msfile.parse_name(path)
        chunks = msfile.load(path, pre, fid)
        new = []
        for ci, ch in enumerate(chunks):
            pref = '%s:c%02x:' % (stem, ci)
            sub = {k[len(pref):]: v['t'] if isinstance(v, dict) else v for k, v in tr.items() if k.startswith(pref)}
            new.append(msfile.rebuild_chunk(W, ch, sub))
        patched = msfile.encode_chunks(new, pre, fid)
        files += 1
        problems += check_file(path, tr, stem, patched)
    for p in problems[:40]:
        print(p)
    print('%d translated files checked, %d problems' % (files, len(problems)))
    return len(problems)


if __name__ == '__main__':
    sys.exit(1 if main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else '') else 0)
