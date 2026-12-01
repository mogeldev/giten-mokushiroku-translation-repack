#!/usr/bin/env python
"""Optional quality-of-life byte patches for the script files.

A qol.json lists raw insertions into a record's payload:

  {"patches": [{"file": "MS002D", "chunk": 0, "record": 4, "at": 0, "insert": "1fc500ff"}]}

`insert` is hex bytes put at `at` (record-relative).  The chunk is rebuilt with the new
record length; records are addressed by id and jumps are relative to their own record, so a
record simply gets longer.

  python qol.py apply <DDS98 dir> <qol.json> <out dir>
"""
import os, sys, json, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import progress
import msfile


def apply(D, qol_json, outdir):
    qol = json.load(open(qol_json, encoding='utf-8'))
    os.makedirs(outdir, exist_ok=True)
    by_file = {}
    for p in qol.get('patches', []):
        by_file.setdefault((p['file'], p['chunk']), []).append(p)
    for (stem, ci), patches in by_file.items():
        path = os.path.join(D, stem + '.BIN')
        pre, fid = msfile.parse_name(path)
        chunks = msfile.load(path, pre, fid)
        old = bytes(chunks[ci])
        recs = msfile.parse_chunk(old)
        want = {p['record']: p for p in patches}
        out = bytearray(struct.pack('<H', len(recs)))
        for rec in recs:
            payload = rec.payload
            if rec.rid in want:
                p = want[rec.rid]
                at = p.get('at', 0)
                payload = payload[:at] + bytes.fromhex(p['insert']) + payload[at:]
                assert len(payload) < 0xFFFF
            if rec.cond:
                out += struct.pack('<BHBBH', rec.rid, 0xFFFF, rec.cond[0], rec.cond[1], len(payload))
            else:
                out += struct.pack('<BH', rec.rid, len(payload))
            out += payload
        chunks[ci] = bytes(out)
        open(os.path.join(outdir, stem + '.BIN'), 'wb').write(msfile.encode_chunks(chunks, pre, fid))
        progress.detail('qol: %s chunk %d, %d patch(es)' % (stem, ci, len(patches)))


if __name__ == '__main__':
    if sys.argv[1] == 'apply':
        apply(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        raise SystemExit(__doc__)
