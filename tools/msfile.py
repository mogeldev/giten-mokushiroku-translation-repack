#!/usr/bin/env python
"""MS/ID script text: extract translation units and rebuild translated files.

Structure (docs/scripts.md): file = [u16 len][XOR payload] chunks; chunk = [u16 count]
[records]; record = [u8 id][u16 len | ffff u8 grp u8 bit u16 len][len bytes].  Dialogue is
the byte stream itself: printable bytes are text, everything else is an opcode.  Dictionary
calls (`0N RR`, ops 1..8) print text from MS7F0N records; this tool expands them into the
translation unit (their own tags except {n}/{page}/{gaiji}/{dict} are dropped, so the
translation is one readable sentence) and on rebuild inlines the English.  Bytecode
dictionary records stay as `{dictN:RR!}` calls.

Relative jumps (J operands) are recomputed chunk-wide after text lengths change: every J
target is expressed as a chunk offset and mapped through the rebuilt chunk.

Usage:
  python msfile.py extract <DDS98 dir> <out.json>
  python msfile.py selftest <DDS98 dir>          round trip with no translations
  python msfile.py apply <DDS98 dir> <tr.json> <out dir>
"""
import os, re, sys, json, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import script_decode as S
import progress
import gmt_container as G

TEXT_TAGS = S.TEXT_TAGS
DICT_OPS = range(1, 9)
TOKEN = re.compile(r'\{([^{}]*)\}')


# ------------------------------------------------------------------ parsing
class Rec:
    __slots__ = ('rid', 'cond', 'off', 'payload', 'hdr_off', 'hdr_len', 'cont')

    def __init__(s, rid, cond, off, payload, hdr_off, hdr_len, cont):
        s.rid, s.cond, s.off, s.payload = rid, cond, off, payload
        s.hdr_off, s.hdr_len, s.cont = hdr_off, hdr_len, cont


def parse_chunk(ch):
    # Walk to the end of the chunk instead of trusting the u16 count: third-party patches
    # (the fan translation) store a wrong count byte; the records themselves are intact.
    p = 2
    recs = []
    while p < len(ch):
        hdr = p
        rid = ch[p]
        ln = struct.unpack_from('<H', ch, p + 1)[0]
        p += 3
        cond = None
        if ln == 0xFFFF:
            cond = (ch[p], ch[p + 1])
            ln = struct.unpack_from('<H', ch, p + 2)[0]
            p += 4
        recs.append(Rec(rid, cond, p, bytes(ch[p:p + ln]), hdr, p - hdr, memoryview(ch)[p + ln:]))
        p += ln
    assert p == len(ch), 'record table ends at %d of %d' % (p, len(ch))
    return recs


class ReDec(S.Dec):
    """S.Dec plus byte spans and the positions of relative-jump words."""

    def __init__(s, b, cont=b''):
        super().__init__(b, cont)
        s.spans = []
        s.jumps = []

    def jump(s):
        w0 = s.p
        w = s.word()
        t = (s.p + (w if w < 0x8000 else w - 0x10000)) & 0xFFFF
        s.jumps.append((w0, t))
        return ('J', t)

    def next(s):
        a = s.p
        r = super().next()
        s.spans.append((a, s.p))
        return r


def items_of(rec):
    """-> (items, jumps); raises ValueError on undecodable records."""
    d = ReDec(rec.payload, rec.cont)
    out = []
    while d.p < len(rec.payload):
        out.append(d.next())
    return [d.spans[i] + (out[i][1], out[i][2]) for i in range(len(out))], d.jumps


# ------------------------------------------------------------------ rendering
def tag_str(op, args):
    t = S.tag_text(op, args)
    return t[:-1] if t.endswith('\n') else t


_EXP = re.compile(r'\{(?!n\}|page\}|gaiji:|dict)[^{}]*\}')


def dict_plain(W, n, rid, depth=0):
    """Dictionary record text for a translation unit: tags except {n}/{page}/{gaiji}/{dict}
    are dropped (an inlined sentence should not carry the fragment's colours/timings)."""
    t = W.dict_text(n, rid)
    if depth == 0:
        t = _EXP.sub('', t)
    return t


def render_run(W, items, i, labels=frozenset()):
    """-> (text, next_i, kind) with kind 'plain' | 'frag' (bytecode dict calls kept as
    {dictN:RR!} markers) | 'skip' (an inlined expansion itself contains markers, so the
    run cannot be expressed as tags + text and is left untranslated)."""
    out = []
    kind = 'plain'
    i0 = i
    while i < len(items):
        a, b, k, x = items[i]
        if i > i0 and a in labels:
            break
        if k == 'text':
            out.append(x)
        elif k == 'gaiji':
            out.append('{gaiji:%02x%02x}' % (x[0], x[1]))
        elif k == 'op' and x[0] in DICT_OPS:
            t = W.dict_text(x[0], x[1][0])
            if t.startswith('{dict'):
                kind = 'frag'
                out.append('{dict%d:%02x!}' % (x[0], x[1][0]))
            else:
                t = _EXP.sub('', t).replace('\n', '')
                if '{' in t:
                    kind = 'skip'
                out.append(t)
        elif k == 'op' and x[0] in TEXT_TAGS:
            out.append(tag_str(x[0], x[1]))
        else:
            break
        i += 1
    return ''.join(out), i, kind


def runs_of(W, items, labels=frozenset()):
    """-> [(i0, i1, text, kind)]"""
    out = []
    i = 0
    while i < len(items):
        a, b, k, x = items[i]
        if k in ('text', 'gaiji') or (k == 'op' and (x[0] in DICT_OPS or x[0] in TEXT_TAGS)):
            t, j, kind = render_run(W, items, i, labels)
            out.append((i, j, t, kind))
            i = j
        else:
            i += 1
    return out


def labels_of(items):
    return {a[1] for at, b, k, x in items if k == 'op'
            for a in S.walk(x[1]) if isinstance(a, tuple) and a[0] == 'J'}


# ------------------------------------------------------------------ translation text
def _enc_ascii(t, key):
    try:
        return t.encode('ascii')
    except UnicodeEncodeError:
        raise ValueError('%s: non-ASCII character in %r' % (key, t))


def _tokens(s):
    out, p = [], 0
    for m in TOKEN.finditer(s):
        if m.start() > p:
            out.append(('t', s[p:m.start()]))
        out.append(('g', m.group(1)))
        p = m.end()
    if p < len(s):
        out.append(('t', s[p:]))
    return out


def emit_run2(payload, W, items, i0, i1, text, key):
    own = []
    for i in range(i0, i1):
        a, b, k, x = items[i]
        if k == 'op' and x[0] in DICT_OPS:
            if W.dict_text(x[0], x[1][0]).startswith('{dict'):
                own.append(('call', 'dict%d:%02x!' % (x[0], x[1][0]), payload[a:b]))
        elif k == 'op' and x[0] in TEXT_TAGS:
            if x[0] not in (0x00A, 0x1BA):          # {n}/{page} are free tokens (re-emitted as bytes)
                own.append(('tag', tag_str(x[0], x[1])[1:-1], payload[a:b]))
    out = bytearray()
    ti = 0
    for kind, val in _tokens(text):
        if kind == 't':
            out += _enc_ascii(val, key)
            continue
        if val == 'n':
            out.append(0x0A)
        elif val == 'page':
            out += b'\x1f\xba'
        elif val.startswith('gaiji:'):
            out += bytes.fromhex(val[6:])
        else:
            if ti >= len(own) or own[ti][1] != val:
                raise ValueError('%s: expected %r, got %r'
                                 % (key, own[ti][1] if ti < len(own) else '<end>', val))
            out += own[ti][2]
            ti += 1
    if ti != len(own):
        raise ValueError('%s: missing tag %r' % (key, own[ti][1]))
    return bytes(out)


# ------------------------------------------------------------------ rebuild
def rebuild_record(W, rec, tr, incoming=frozenset()):
    """-> (payload_new, segments[(old_rel, old_end, new_rel)], jumps, word_new_positions)
    `incoming`: record-relative offsets other records jump to; a run they land in stays verbatim."""
    items, jumps = items_of(rec)
    labels = labels_of(items) | set(incoming)
    runs = runs_of(W, items, labels)
    edits = {}          # i0 -> (i1, new_bytes)
    for i0, i1, t, kind in runs:
        key = 'r%02x:%04x' % (rec.rid, items[i0][0])
        if key not in tr or kind == 'skip':
            continue
        end = items[i1][0] if i1 < len(items) else len(rec.payload)
        if any(items[i0][0] < lab < end for lab in labels):
            continue    # a jump enters this run: leave it verbatim
        edits[i0] = (i1, emit_run2(rec.payload, W, items, i0, i1, tr[key], key))
    out = bytearray()
    segs = []           # (old_abs, old_end, new_abs) relative to record start
    i = 0
    while i < len(items):
        if i in edits:
            i1, nb = edits[i]
            old_a, old_b = items[i][0], (items[i1][0] if i1 < len(items) else len(rec.payload))
            segs.append((old_a, old_b, len(out)))
            out += nb
            i = i1
        else:
            a, b = items[i][0], items[i][1]
            segs.append((a, b, len(out)))
            out += rec.payload[a:b]
            i += 1
    # any payload bytes after the last item? (impossible: items cover the payload)
    word_new = {}
    for w0, tgt in jumps:
        hit = [s for s in segs if s[0] <= w0 < s[1]]
        if not hit:
            word_new[w0] = None
            continue
        s = hit[0]
        word_new[w0] = s[2] + (w0 - s[0])
    return bytes(out), segs, jumps, word_new


def rebuild_chunk(W, chunk, tr):
    """Rebuild with translations; a record whose jumps cannot be remapped stays raw."""
    if _data_driven(chunk):
        progress.detail('  ! chunk kept raw: original jumps into data / mid-instruction')
        return bytes(chunk)
    skip = set()
    while True:
        out, failed = _rebuild_once(W, chunk, tr, skip)
        new = failed - skip
        if not new:
            return out
        skip |= new


def _data_driven(chunk):
    """True if some jump in the untouched chunk lands mid-instruction or outside the chunk.
    Those chunks (MS0031, MS610D, MS6200, MS6500, MS0080) are executed through data the
    decoder cannot see; moving any byte in them is unsafe."""
    recs = parse_chunk(chunk)
    starts, jl = set(), []
    for r in recs:
        try:
            items, js = items_of(r)
        except (ValueError, AssertionError):
            return True
        starts.update(r.off + it[0] for it in items)
        starts.add(r.off + len(r.payload))
        jl += [r.off + t for _, t in js]
    return any(T not in starts and T != len(chunk) for T in jl)


def _rebuild_once(W, chunk, tr, skip):
    failed = set()
    recs = parse_chunk(chunk)
    # jumps may cross record boundaries (MS0031, MS610D, MS6200 ...): collect every target
    # chunk-wide and hand each record the ones that land inside it
    incoming = {id(r): set() for r in recs}
    for src in recs:
        try:
            _, js = items_of(src)
        except (ValueError, AssertionError):
            continue
        for _, tgt in js:
            T = src.off + tgt
            for r in recs:
                if r.off <= T < r.off + len(r.payload):
                    if r is not src:
                        incoming[id(r)].add(T - r.off)
                    break
            else:
                continue
            # a jump that lands mid-instruction (data-driven in the original VM) pins its
            # target record: byte positions inside it must not move
            try:
                starts = {it[0] for it in items_of(r)[0]}
            except (ValueError, AssertionError):
                starts = set()
            if T - r.off not in starts:
                skip.add(r.rid)
                skip.add(src.rid)
    built = []          # (rec, payload_new, segs, jumps, word_new)
    for rec in recs:
        try:
            if rec.rid in skip:
                raise ValueError('jump remap failed earlier')
            payload_new, segs, jumps, word_new = rebuild_record(W, rec, tr, incoming[id(rec)])
        except (ValueError, AssertionError) as e:
            progress.detail('  ! record %02x kept raw: %s' % (rec.rid, e))
            payload_new, segs = rec.payload, [(0, len(rec.payload), 0)]
            # its bytes do not move, but jumps into other (rebuilt) records still need remapping
            try:
                jumps = items_of(rec)[1]
            except (ValueError, AssertionError):
                jumps = []
            word_new = {w0: w0 for w0, _ in jumps}
        built.append((rec, payload_new, segs, jumps, word_new))
    # offsets in the new chunk
    new_chunk = bytearray(struct.pack('<H', len(recs)))
    maps = []           # (old_abs, old_end, new_abs) chunk-wide
    rec_new_off = {}
    for rec, payload_new, segs, jumps, word_new in built:
        new_hdr = len(new_chunk)
        if rec.cond:
            new_chunk += struct.pack('<BHBBH', rec.rid, 0xFFFF, rec.cond[0], rec.cond[1], len(payload_new))
        else:
            new_chunk += struct.pack('<BH', rec.rid, len(payload_new))
        new_off = len(new_chunk)
        rec_new_off[id(rec)] = new_off
        maps.append((rec.hdr_off, rec.hdr_off + rec.hdr_len, new_hdr))
        for old_a, old_b, new_a in segs:
            maps.append((rec.off + old_a, rec.off + old_b, new_off + new_a))
        new_chunk += payload_new
    maps.sort()

    maps.append((len(chunk), len(chunk) + 1, len(new_chunk)))      # jump to the chunk end

    def m(x):
        lo, hi = 0, len(maps)
        while lo < hi:
            mid = (lo + hi) // 2
            if maps[mid][0] <= x:
                lo = mid + 1
            else:
                hi = mid
        if lo == 0:
            raise ValueError('offset %d below the first segment' % x)
        a, b, nb = maps[lo - 1]
        if not (a <= x < b):
            raise ValueError('offset %d is inside a translated span' % x)
        return nb + (x - a)

    for rec, payload_new, segs, jumps, word_new in built:
        for w0, tgt in jumps:
            if word_new.get(w0) is None:
                continue
            new_word = rec_new_off[id(rec)] + word_new[w0]
            try:
                new_tgt = m(rec.off + tgt)
            except ValueError:
                failed.add(rec.rid)   # target inside a translated run: rebuild this record raw
                continue
            disp = (new_tgt - (new_word + 2)) & 0xFFFF
            new_chunk[new_word:new_word + 2] = struct.pack('<H', disp)

    # verify the result really decodes and every jump lands on an instruction boundary
    try:
        check = parse_chunk(new_chunk)
    except (ValueError, AssertionError):
        return bytes(new_chunk), failed | {r[0].rid for r in built}
    for crec in check:
        if crec.rid in skip:
            continue
        try:
            citems, cjumps = items_of(crec)
        except (ValueError, AssertionError):
            failed.add(crec.rid)
            continue
        cstarts = {it[0] for it in citems} | {len(crec.payload)}
        for _, tgt in cjumps:
            if 0 <= tgt < len(crec.payload) and tgt not in cstarts:
                failed.add(crec.rid)
                break
    return bytes(new_chunk), failed


# ------------------------------------------------------------------ container
def encode_chunks(chunks, prefix, fid):
    flags = G.xor_flags(prefix, fid, chunks)
    out = bytearray()
    for c, x in zip(chunks, flags):
        body = c
        if x:
            k = (len(c) & 0xFF) ^ (len(c) >> 8)
            enc = bytearray()
            for b in c:
                enc.append(b ^ k)
                k = enc[-1]
            body = bytes(enc)
        out += struct.pack('<H', len(body))
        out += body
    return bytes(out)


def load(path, prefix, fid):
    return G.decode(open(path, 'rb').read(), prefix, fid)


def parse_name(fn):
    stem = os.path.splitext(os.path.basename(fn))[0].upper()
    if stem.startswith('MS') or stem.startswith('ID'):
        return stem[:2], int(stem[2:], 16)
    return None, None


# ------------------------------------------------------------------ modes
def script_files(D):
    out = []
    for fn in sorted(os.listdir(D)):
        if not fn.upper().endswith('.BIN'):
            continue
        pre, fid = parse_name(fn)
        if pre in ('MS', 'ID'):
            out.append(os.path.join(D, fn))
    return out


def extract(D, out_json):
    W = S.World(D)
    units = {}
    stats = {'full': 0, 'frag': 0, 'skip': 0}
    for path in script_files(D):
        pre, fid = parse_name(path)
        fn = os.path.basename(path).upper()
        try:
            chunks = load(path, pre, fid)
        except Exception:
            continue
        for ci, ch in enumerate(chunks):
            try:
                recs = parse_chunk(ch)
            except AssertionError:
                continue
            for rec in recs:
                try:
                    items, jumps = items_of(rec)
                except Exception:
                    continue
                labels = labels_of(items)
                for i0, i1, t, kind in runs_of(W, items, labels):
                    if not any(c.isalnum() for c in re.sub(r'\{[^}]*\}', '', t)):
                        continue
                    key = '%s:c%02x:r%02x:%04x' % (fn[:-4], ci, rec.rid, items[i0][0])
                    end = items[i1][0] if i1 < len(items) else len(rec.payload)
                    if kind == 'skip' or any(items[i0][0] < lab < end for lab in labels):
                        stats['skip'] += 1
                        continue
                    mode = 'frag' if kind == 'frag' else 'full'
                    if key in units:
                        key += '#2'
                    units[key] = {'t': t, 'm': mode, 'f': fn[:-4]}
                    stats[mode] += 1
    json.dump(units, open(out_json, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
    progress.detail('extracted %d units: %r' % (len(units), stats))


def apply(D, tr_json, outdir):
    tr = json.load(open(tr_json, encoding='utf-8'))
    os.makedirs(outdir, exist_ok=True)
    W = S.World(D)
    n = 0
    for path in script_files(D):
        pre, fid = parse_name(path)
        fn = os.path.basename(path)
        stem = fn.rsplit('.', 1)[0].upper()
        chunks = load(path, pre, fid)
        new_chunks = []
        for ci, ch in enumerate(chunks):
            sub = {}
            pref = '%s:c%02x:' % (stem, ci)
            for k, v in tr.items():
                if k.startswith(pref):
                    sub[k[len(pref):]] = v['t'] if isinstance(v, dict) else v
            new_chunks.append(rebuild_chunk(W, ch, sub))
        open(os.path.join(outdir, fn), 'wb').write(encode_chunks(new_chunks, pre, fid))
        n += 1
    progress.detail('wrote %d files to %s' % (n, outdir))


def selftest(D):
    W = S.World(D)
    bad = 0
    n = 0
    for path in script_files(D):
        pre, fid = parse_name(path)
        raw = open(path, 'rb').read()
        chunks = G.decode(raw, pre, fid)
        new_chunks = [rebuild_chunk(W, ch, {}) for ch in chunks]
        out = encode_chunks(new_chunks, pre, fid)
        n += 1
        if out != raw:
            bad += 1
            print('MISMATCH %s: %d vs %d bytes' % (os.path.basename(path), len(out), len(raw)))
            for i, (a, b) in enumerate(zip(out, raw)):
                if a != b:
                    print('  first diff at 0x%x: %02x != %02x' % (i, a, b))
                    break
    print('selftest: %d files, %d mismatches' % (n, bad))
    return bad


if __name__ == '__main__':
    if sys.argv[1] == 'extract':
        extract(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == 'selftest':
        sys.exit(1 if selftest(sys.argv[2]) else 0)
    elif sys.argv[1] == 'apply':
        apply(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        raise SystemExit(__doc__)
