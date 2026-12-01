# Event-script (MS%.4x / ID%.4x) disassembler for Giten Megami Tensei (DDS98). Spec: ../docs/scripts.md
# Usage: python -I -X utf8 script_decode.py <DDS98 dir> <outdir>
# Writes <outdir>/<file>.txt listings, script_ops.json, summary.txt. Opcode names come from ET7F00 on the disc.
import os, sys, re, json, struct
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gmt_container as G

# Operand formats, read from each handler of the dispatch table 1603:5aa6 (dispatcher 1603:5a74) with a
# static tracer over the operand fetchers (see scripts.md). Tokens:
#  B byte  W word  J rel16 jump (target = pc after the word + value, 1603:848e)  F flag ref (B grp|0x80=not, B bit; 1603:8038)
#  R record ref (B file, B record; 1603:836a)  V value (1603:9b28)  U unit ref (B kind, V index; 1603:d074)
#  S string operand (1603:97e6)  L branch list (1603:eedc)  FL flag list (1603:72fa)  BL byte list to 0xff (1603:c4f2)
#  VL value list to -1 (1603:d692)  WAIT (1603:c1ea)  BOSS (25ca:0956)
FMT_GROUPS = {
    '': '000 00a 01b 01c 110 121 122 123 124 125 126 127 128 129 12a 12b 12c 12d 12e 132 133 134 135 136 137 138 139 '
        '13a 13b 157 159 15a 15b 162 163 164 165 166 167 168 169 16a 16b 16c 16d 16e 1b2 1b7 1ba 1d0 1d1 1d2 1d3 1de 1df '
        '1e1 1e2 1e3 1e4 1e5 1e7 1f6 1f7 1f8 1fa 1fb 1fd 1fe 200 201 202 203 208 20a 20b 20c 20d 211 221 222 22e 22f '
        '230 233 234 267 269 26a 26c 272 274 27e 27f 280 283 29c 29f 2a7 2c9 2d2 2d6 2e4 2fe',
    'B': '001 002 003 004 005 006 007 008 26f',
    'J F': '009 00b 179 17a 17b 17c 17d 17e 2a8',
    'R': '00c 00d 2cb',
    'L': '00e 00f 111 112 117 118 11b 11c 11d 11e',
    'J V': '010 011 012 013 014 015 016 017 105 106 107 108 109 10a 10b 10c 1a5 1a6 212 213 214 215 2ce 2cf 2e1 '
           '17f 180 181 182 183 184',
    'J V V': '185 186 187 188 189 18a',
    'J': '018 158 18b 18c 18d 18e 18f 190 191 192 193 194 195 196 197 198 199 19a 19d 19e 1ab 1ac 1ad 1ae 1af 1b0 '
         '218 219 21a 21b 21c 21d 244 245 246 247 248 249 24a 24b 24c 24d 24e 24f 250 251 25e 25f 275 276 277 278 '
         '294 295 296 297 2f8 2f9',
    'F': '019 01a 156',
    'S': '101',
    'V': '102 10d 10e 10f 11f 120 12f 130 131 13c 13d 15c 15d 15e 15f 160 161 172 1b1 1bb 1bd 1bf 1c1 1c4 1c5 1d6 '
         '1d7 1d8 1d9 1da 1db 1dc 1dd 1f9 1fc 1ff 207 209 23e 273 285 286 287 2b7 2ba 2bc 2bf 2da 2dd 2e2 2e9 2eb '
         '2ed 2f3 2f7 2fa',
    'U L': '113 114 115 116', 'V L': '119 11a 2b0 2b1', 'U': '13e 13f 140 141 1cf',
    'V V V': '170 205 2b3 2b6 2c7 2e0 2ec 2ee 2ef', 'V V V V V': '171 173 204 29d 2ea',
    'V V': '177 178 1c3 1cd 1ce 21f 220 262 263 264 26d 26e 270 271 2ae 2bb 2c5 2c8 2de 2e5 2e6 2fd',
    'J U': '19b 19c 19f 1a0 1a1 1a2 1a3 1a4 1a9 1aa 25c 25d',
    'B B': '1bc 1be 1c0 1eb 1ec 1ed 1ee 1ef 1f0 1f5 20e 20f 231 232 243 279 27a 27b 27c 27d 281 282 29a 2a2 2aa 2ad '
           '2b4 2c1 2c2 2e3 2e7 23d',
    'B B B B': '1c2 1e9 1ea', 'U V': '1c7 1c8 1c9 1ca 1cb 1cc 1d4 1d5 240 241 242',
    'B B V': '1e8 1f1 1f2 2a1 2a5 2a6 2d4 2d7 2fc 14c 14d 14e 14f 150 151 152 153 154 155 2c4 23c',
    'B B V V': '1f3 223 224 225 226 227 228 229 22a 22b 22c 265 2a4 2d5 142 143 144 145 146 147 148 149 14a 14b 2c3',
    'B B V V V': '1f4 22d', 'J U V': '216 217', 'W W': '236', 'U B V': '23a', 'W B W': '23b',
    'V V V V': '266 268 29b 29e 2db', 'V W': '26b', 'B B V V V V R V V V V V': '298',
    'V B B': '299 2a0 2af 2b8 2c0 2ca 2cc 2df 2f2 2fb', 'B B V B B': '2a3', 'B B V V V V': '2a9',
    'B B V V V B B': '2ab', 'B B V V B B': '2ac', 'B B B B B B B B B B': '2b2', 'J V V V': '2b9',
    'V V V V V V': '2bd', 'V V B B V': '2c6', 'V B B B B': '2cd 2f4', 'B B U V': '2d0', 'U V V V': '2d1',
    'B B U': '2d3', 'V V V B B V': '2d8', 'B B B B B B V V V': '2d9', 'B B V V V V V': '2dc', 'V R': '2e8',
    'V V B B': '2f0', 'B B B B V V': '2f1', 'U F V': '2f5', 'U F B B': '2f6',
    'J FL': '103 104', 'J VL': '1a7 1a8', 'BL': '21e', 'WAIT': '210', 'BOSS': '2be',
}
FMT = {int(op, 16): f.split() for f, ops in FMT_GROUPS.items() for op in ops.split()}
END_OPS = {0x000, 0x110, 0x1e5}          # handler 1603:6a37 (return from record)
ALIAS = {0x162: 0x1de}                   # 1603:60d4: 0x162 re-dispatches as 0x1de
# English glosses for the opcodes other agents need (ET7F00 gives the Japanese debug name of every opcode)
EN = {0x000: 'return', 0x009: 'if_flag_clear_goto', 0x00a: 'newline', 0x00b: 'if_flag_set_goto', 0x00c: 'jump_rec',
      0x00d: 'call_rec', 0x00e: 'random_branch', 0x00f: 'command_branch', 0x018: 'goto', 0x019: 'flag_on',
      0x01a: 'flag_off', 0x101: 'print_str', 0x102: 'print_num', 0x103: 'if_any_flags_goto', 0x104: 'if_all_flags_goto',
      0x10d: 'battle', 0x10e: 'battle_ambush', 0x10f: 'battle_pc_ambush', 0x110: 'battle_end', 0x112: 'choice_call',
      0x13e: 'party_demon', 0x140: 'summon', 0x15c: 'macca_add', 0x15d: 'macca_sub', 0x15e: 'mag_add',
      0x15f: 'mag_sub', 0x160: 'item_get', 0x161: 'item_remove', 0x170: 'font_load', 0x171: 'picture_show',
      0x172: 'picture_hide', 0x173: 'fullscreen_picture', 0x177: 'fade_in', 0x178: 'fade_out', 0x1b1: 'menu_clear',
      0x1b2: 'menu_add', 0x1b7: 'menu_end', 0x1ba: 'page', 0x1c4: 'se', 0x1c5: 'bgm', 0x1d0: 'narrator',
      0x1d1: 'narrator_end', 0x1d2: 'speaker', 0x1d3: 'speaker_end', 0x1e5: 'talk_end', 0x1e8: 'var_set',
      0x204: 'map3d_warp', 0x205: 'map2d_warp', 0x207: 'win_open', 0x208: 'win_close', 0x210: 'wait',
      0x21e: 'move', 0x2be: 'boss_battle', 0x2cd: 'shop_item_select', 0x2d6: 'game_end', 0x2eb: 'battle_bgm',
      0x2f0: 'item_get2'}
FLAG_GROUP_LOCAL = 0x0e                  # 1603:7f10: group 0x0e = per-script local flags, else ds:79e2 + 32*group

def load_names(D):
    """opcode -> Japanese debug name, from ET7F00 (records u16 op, u8, u8, u16 name offset; verified layout)."""
    try: ch = G.decode(open(os.path.join(D, 'ET7F00.BIN'), 'rb').read(), 'ET', 0x7f00)[0]
    except OSError: return {}
    names, p = {}, 0
    first = struct.unpack_from('<H', ch, 4)[0]
    while p + 6 <= first:
        op, a, b, no = struct.unpack_from('<HBBH', ch, p); p += 6
        if op == 0xffff: break
        names[op] = ch[no:ch.index(0, no)].decode('cp932', 'replace')
    return names

def parse_records(ch):
    """1603:9458: u16 count, then records [u8 id][u16 len | ffff u8 grp u8 bit u16 len][len bytes].
    Returns (id, cond, data, cont): cont is the rest of the chunk. The VM reads operands straight from the
    loaded file buffer (1603:8448 stores segment:offset, 1603:55a0 reads without a length check), so the
    final instruction of a record can consume bytes of the next record header; cont keeps those bytes."""
    mv = memoryview(ch)
    n = struct.unpack_from('<H', ch, 0)[0]; p = 2; out = []
    for _ in range(n):
        rid = ch[p]; ln = struct.unpack_from('<H', ch, p + 1)[0]; p += 3; cond = None
        if ln == 0xffff:                       # record exists only if flag (grp,bit) is set (1603:9536 -> 806e)
            cond = (ch[p], ch[p + 1]); ln = struct.unpack_from('<H', ch, p + 2)[0]; p += 4
        out.append((rid, cond, mv[p:p + ln], mv[p + ln:])); p += ln
    assert p == len(ch), 'record table ends at %d of %d' % (p, len(ch))
    return out

def load_script(D, fn):
    pre = 'ID' if fn.upper().startswith('ID') else 'MS'
    chunks = G.decode(open(os.path.join(D, fn), 'rb').read(), pre)
    return [(ci, parse_records(c)) for ci, c in enumerate(chunks) if len(c) > 2 or (len(c) == 2 and c != b'\0\0')]

def is_lead(b): return 0x81 <= b <= 0x9f or 0xe0 <= b <= 0xfc   # _mbctype bit 4 at ds:4deb (1603:5512)
def is_trail(b): return 0x40 <= b <= 0x7e or 0x80 <= b <= 0xfc  # the PC-98 SJIS trail range
def is_text1(b): return 0x20 <= b <= 0x7e or 0xa1 <= b <= 0xdf   # printable single bytes (0:1ed8)

def gaiji(b, c):
    """An unassigned lead/trail pair: 0xeb is a private lead outside JIS X 0208 (ku 86 gap), the
    only such pair in the shipped data is eb 9f (23 uses) / eb b7 (1). Rendered as a named slot."""
    return '{gaiji:%02x%02x}' % (b, c)

def id_file_table(data, cont, p):
    """The inline ID-record table that follows `0x011`'s operands: entries of {file, rec, key},
    a 0x00 byte after each entry whose key is not 0xff, and the key 0xff entry ending the table.
    Every entry's file is an ID file (>= 0xe0) and the keys are 1, 2, ... 0xff (47 tables in
    MS610D/MS6200). Returns ([entries], bytes consumed) or (None, 0).  [v shape / g meaning]"""
    def at(i):
        if p + i < len(data): return data[p + i]
        q = p + i - len(data)
        return cont[q] if q < len(cont) else 0
    ent = []; q = 0
    while len(ent) < 40:
        f, r, k = at(q), at(q + 1), at(q + 2)
        if f < 0x80: return None, 0
        ent.append((f, r, k)); q += 3
        if k == 0xff: return ent, q
        if at(q) != 0x00: return None, 0
        q += 1
    return None, 0

class Dec:
    """Linear disassembler for one record. Raises ValueError on anything it cannot place.
    Operands may read past the record end into cont (the following bytes of the loaded chunk)."""
    def __init__(s, b, cont=b''): s.b = b; s.cont = cont; s.p = 0; s.pad = 0
    def byte(s):
        if s.p < len(s.b): s.p += 1; return s.b[s.p - 1]
        q = s.p - len(s.b)
        if q < len(s.cont): s.p += 1; return s.cont[q]
        if s.pad < 32:                       # past the loaded chunk: assume the buffer is zero-filled
            s.p += 1; s.pad += 1; return 0
        raise ValueError('operand more than 32 bytes past the end of the chunk')
    def peek(s, i=0):
        """The byte i past the cursor, without consuming it (same fallbacks as byte())."""
        if s.p + i < len(s.b): return s.b[s.p + i]
        q = s.p + i - len(s.b)
        return s.cont[q] if q < len(s.cont) else 0
    def word(s): return s.byte() | s.byte() << 8
    def val(s):
        """1603:9c94: type byte, then operands by type (table at 1603:9cbc)."""
        t = s.byte()
        if t == 0: return ('c', s.byte())
        if t == 1 or 0x0d <= t <= 0x18: return ('c', s.word())
        if t == 2: return ('c', s.word() | s.word() << 16)
        if t == 3: return ('var', s.byte())
        if t == 4: b = s.byte(); return ('c', b - 256 if b > 127 else b)
        if t == 5: w = s.word(); return ('c', w - 65536 if w > 32767 else w)
        if t in (6, 7, 0x4b, 0x4c, 0x4d, 0x4e, 0x4f): return ('v%02x' % t, s.val())
        if t in (9, 0x0b, 0x2a): return ('v%02x' % t, s.word())
        if t in (0x28, 0x29): return ('v%02x' % t, s.byte())
        if t == 0x0a or t == 0x0c or 0x19 <= t <= 0x27 or 0x2b <= t <= 0x30 or 0x38 <= t <= 0x4a or 0x50 <= t <= 0x5d:
            return ('v%02x' % t, s.unit())
        return ('v%02x' % t,)               # 08, 31-37, >= 5e: no operand (1603:a33a)
    def unit(s): k = s.byte(); return ('unit', k, s.val())
    def string(s):
        t = s.byte()
        if t in (0, 1, 2, 3, 7, 8, 9, 10, 11, 16, 18): return ('str%d' % t, s.byte(), s.val())
        return ('str%d' % t, s.val())
    def jump(s): w = s.word(); return ('J', (s.p + (w if w < 0x8000 else w - 0x10000)) & 0xffff)
    def flag(s): g = s.byte(); return ('F', g, s.byte())
    def rec(s): f = s.byte(); return ('R', f, s.byte())
    def operands(s, op):
        out = []
        for t in FMT.get(op, []):
            if t == 'B': out.append(s.byte())
            elif t == 'W': out.append(s.word())
            elif t == 'V': out.append(s.val())
            elif t == 'U': out.append(s.unit())
            elif t == 'S': out.append(s.string())
            elif t == 'J': out.append(s.jump())
            elif t == 'F': out.append(s.flag())
            elif t == 'R': out.append(s.rec())
            elif t == 'L':                       # 1603:eedc: {key, kind, kind ? J : R} until key 0xff
                lst = []
                while True:
                    k = s.byte()
                    if k == 0xff: break
                    lst.append((k, s.jump() if s.byte() else s.rec()))
                out.append(('L', lst))
            elif t == 'FL':                      # 1603:72fa: flag pairs until first byte 0xff (pair still read)
                lst = []
                while True:
                    f = s.flag()
                    if f[1] == 0xff: break
                    lst.append(f)
                out.append(('FL', lst))
            elif t == 'BL':
                lst = []
                while True:
                    b = s.byte()
                    if b == 0xff: break
                    lst.append(b)
                out.append(('BL', lst))
            elif t == 'VL':                      # until a value == -1; only constants can be checked statically
                lst = []
                while True:
                    v = s.val()
                    if v[0] == 'c' and v[1] in (-1, 0xffff, 0xffffffff): break
                    lst.append(v)
                out.append(('VL', lst))
            elif t == 'WAIT':                    # 1603:c1ea: B, B mode, mode 0/2 -> B
                a = s.byte(); m = s.byte(); out += [a, m] + ([s.byte()] if m in (0, 2) else [])
            elif t == 'BOSS':                    # 25ca:0956: B mode; mode != 0 -> B B, else 6 values
                m = s.byte(); out.append(m)
                out += [s.byte(), s.byte()] if m else [s.val() for _ in range(6)]
        return out
    def next(s):
        """-> (offset, kind, payload): kinds 'text' (str), 'gaiji' (bytes), 'data' (a byte that is
        not text) and 'op' (opcode, operands)."""
        at = s.p; b = s.byte()
        if b >= 0x20:
            if is_lead(b):
                c = s.peek()
                if is_trail(c):
                    c = s.byte()
                    t = bytes((b, c)).decode('cp932', 'replace')
                    if '\ufffd' in t: return at, 'gaiji', bytes((b, c))
                    return at, 'text', t
                # a lead byte whose second byte is not a legal trail: an operand/data byte, not text
                return at, 'data', b
            if is_text1(b): return at, 'text', bytes((b,)).decode('cp932', 'replace')
            return at, 'op', (0x400 | b, [])     # non-printable single byte: dispatch default = no-op
        op = b
        if b in (0x1d, 0x1e, 0x1f): op = (0x300, 0x200, 0x100)[b - 0x1d] + s.byte()   # 1603:60a4/60b4/60c4
        if op > 0x2fe: return at, 'op', (op, [])  # 1603:5a95: out of table -> 1603:6f1c, no operand
        args = s.operands(ALIAS.get(op, op))
        if op == 0x011:
            # the difficulty branch jumps over an inline ID-record table; fold it into the listing
            # as a T pseudo-operand (the VM never reads it — [v] shape, [g] meaning)
            ent, n = id_file_table(s.b, s.cont, s.p)
            if ent:
                s.p += n
                args = args + [('T', ent)]
        return at, 'op', (op, args)

def disasm(b, cont=b''):
    """Instruction fetch stops at the record end; the last instruction may have read into cont."""
    d = Dec(b, cont); out = []
    while d.p < len(b): out.append(d.next())
    return out

def disasm_ex(b, cont=b''):
    """-> (items, overrun) where overrun is how many bytes the final instruction read past the record end."""
    d = Dec(b, cont); out = []
    while d.p < len(b): out.append(d.next())
    return out, max(0, d.p - len(b))

# ---------------------------------------------------------------- rendering
def fv(v):
    if isinstance(v, int): return '%d' % v
    k = v[0]
    if k == 'c': return '#%d' % v[1]
    if k == 'var': return 'var[%d]' % v[1]
    if k == 'unit': return 'unit(%d,%s)' % (v[1], fv(v[2]))
    if k == 'J': return 'L_%04x' % v[1]
    if k == 'F': return '%sflag(%02x:%02x)' % ('!' if v[1] & 0x80 else '', v[1] & 0x7f, v[2])
    if k == 'R': return 'rec(%s:%02x)' % (fname_of(v[1]), v[2])
    if k == 'L': return '{' + ', '.join('%d:%s' % (kk, fv(t)) for kk, t in v[1]) + '}'
    if k == 'T': return '{' + ', '.join('%s:%02x/%02x' % (fname_of(f), r, x) for f, r, x in v[1]) + '}'
    if k in ('FL', 'BL', 'VL'): return '[' + ', '.join(fv(x) for x in v[1]) + ']'
    return k + '(' + ','.join(fv(x) for x in v[1:]) + ')'

def fname_of(f):
    return 'MS%04X' % f if f < 0xe0 else 'id%02X' % f    # 1603:857e: e0..ff resolved by an overlay (ID files, guess)

class World:
    def __init__(s, D):
        s.D = D; s.names = load_names(D); s.files = {}; s.dict_cache = {}; s.missing = Counter()
    def script(s, fn):
        if fn not in s.files:
            try: s.files[fn] = load_script(s.D, fn)
            except OSError: s.files[fn] = None
        return s.files[fn]
    def record(s, fileno, rid):
        sc = s.script('MS%04X.BIN' % fileno)
        if not sc: return None
        for ci, recs in sc:
            for r, cond, b, cont in recs:
                if r == rid: return b, cont
        return None
    def dict_text(s, n, rid, depth=0):
        """@辞書n: 1603:60da -> 83c2: call record rid of MS(7F00+n-1). Expanded recursively."""
    def dict_text(s, n, rid, depth=0):
        """Text of a dictionary record (@辞書n = record `rid` of MS(7F00+n-1)).

        A **text-only** record (print ops, tags, nested dictionary calls and the return) is spliced
        into one string. A **bytecode** record (MS7F03/MS7F04: branches, 1e8, 2b9, 207, 142-154, i.e.
        menus and calculations the VM runs — see docs/gaps-2026-11-19.md §2) cannot be rendered
        statically, so it becomes the marker `{dictN:RR!}` instead of a splice full of `{1e8}`s."""
        key = (n, rid)
        if key in s.dict_cache: return s.dict_cache[key]
        rec = s.record(0x7eff + n, rid); out = []
        if rec is None or depth >= 8:
            s.missing[key] += 1; return '{dict%d:%02x?}' % (n, rid)
        b, cont = rec
        items = disasm(b, cont)
        for at, kind, x in items:
            if kind in ('text', 'gaiji', 'data'): continue
            if 1 <= x[0] <= 8 or x[0] in TEXT_TAGS or x[0] == 0: continue
            s.dict_cache[key] = r = '{dict%d:%02x!}' % (n, rid); return r
        for at, kind, x in items:
            if kind == 'text': out.append(x)
            elif kind == 'gaiji': out.append(gaiji(*x))
            elif kind == 'op' and 1 <= x[0] <= 8: out.append(s.dict_text(x[0], x[1][0], depth + 1))
            elif kind == 'op' and x[0] == 0: break
            elif kind == 'op' and x[0] in TEXT_TAGS: out.append(tag_text(x[0], x[1]))   # keep the operands of print_str/wait/...
            elif kind == 'op': out.append('{%03x}' % x[0])
        s.dict_cache[key] = r = ''.join(out); return r
    def opname(s, op):
        if op == 0x100: return 'nop'          # 1603:6f1c: xor ax,ax; pop si; leave; retf 4 (same handler as out-of-table)
        if op & 0x400: return 'char_%02x' % (op & 0xff)
        return EN.get(op) or s.names.get(op) or ('op_%03x' % op)

TEXT_TAGS = {0x00a: 'n', 0x1ba: 'page', 0x1d0: 'narr', 0x1d1: '/narr', 0x1d2: 'name', 0x1d3: '/name', 0x01b: 'chr',
             0x01c: '/chr', 0x12c: 'rev', 0x12d: '/rev', 0x12e: 'revrev', 0x132: 'opaque', 0x133: 'transp',
             0x134: 'shadow', 0x135: '/shadow', 0x136: 'half', 0x137: 'small', 0x138: 'sup', 0x139: 'sub',
             0x13a: 'attr_save', 0x13b: 'attr_load', 0x12f: 'color', 0x130: 'bgcolor', 0x131: 'shcolor',
             0x13c: 'narr_attr', 0x13d: 'name_attr', 0x101: 'str', 0x102: 'num', 0x210: 'wait', 0x1f9: 'chartime',
             0x1fa: 'chartime_on', 0x1fb: 'chartime_off', 0x1fc: 'chartime_add', 0x1fd: 'noskip', 0x1fe: 'skip',
             0x1ff: 'pagetime', 0x200: 'pagekey', 0x201: 'pagewait', 0x202: 'pagescroll', 0x203: 'pageclear'}

def tag_text(op, args):
    """Rendering of a text-control opcode: {tag} or {tag:operands}; newline keeps a literal \n."""
    t = TEXT_TAGS[op]
    return '{%s%s}' % (t, (':' + ','.join(fv(a) for a in args)) if args else '') + ('\n' if op == 0x00a else '')

def render_text(W, items, i0, stop=frozenset()):
    """items from disasm; returns (text, next index) for a run starting at i0 (text + text-only codes).
    stop = offsets that must not be consumed (labels inside a run); the first item is always rendered."""
    out = []; i = i0; nchar = 0
    while i < len(items):
        at, kind, x = items[i]
        if i > i0 and at in stop: break
        if kind == 'text': out.append(x); nchar += 1
        elif kind == 'gaiji': out.append(gaiji(*x)); nchar += 1
        elif kind == 'op' and 1 <= x[0] <= 8: out.append(W.dict_text(x[0], x[1][0])); nchar += 1
        elif kind == 'op' and x[0] in TEXT_TAGS: out.append(tag_text(x[0], x[1]))
        else: break
        i += 1
    return ''.join(out), i, nchar

def listing(W, fn, sc, links):
    L = []
    for ci, recs in sc:
        for rid, cond, b, cont in recs:
            L.append('')
            L.append('== %s chunk %d rec %02x len %d%s ==' % (fn[:-4], ci, rid, len(b), ' if flag(%02x:%02x)' % cond if cond else ''))
            try: items, over = disasm_ex(b, cont)
            except (ValueError, AssertionError) as e:
                L.append('  !! decode error: %s' % e); links['errors'].append('%s c%d r%02x: %s' % (fn, ci, rid, e)); continue
            labels = {a[1] for at, k, x in items if k == 'op' for a in walk(x[1]) if isinstance(a, tuple) and a[0] == 'J'}
            i = 0
            while i < len(items):
                at, kind, x = items[i]
                if at in labels: L.append('L_%04x:' % at)
                if kind in ('text', 'gaiji') or (kind == 'op' and (1 <= x[0] <= 8 or x[0] in TEXT_TAGS)):
                    # a label inside a text run must stay visible: render_text stops at it instead of
                    # rendering the run twice (the old cut-and-rerender inflated missing_dict counts)
                    t, j, nchar = render_text(W, items, i, labels)
                    if nchar:
                        L.append('  %04x  "%s"' % (at, t.replace('\n', '')))
                        i = j; continue
                if kind == 'data':
                    # a byte that is neither text nor an opcode: print the contiguous run as a comment
                    bs = []
                    while i < len(items) and items[i][1] == 'data' and items[i][0] == at + len(bs):
                        bs.append(items[i][2]); i += 1
                    L.append('  %04x  ; data %s' % (at, ' '.join('%02x' % v for v in bs)))
                    continue
                op, args = x
                L.append('  %04x  %-22s %s' % (at, '%03x %s' % (op & 0x3ff, W.opname(op)), ', '.join(fv(a) for a in args)))
                note(W, fn, ci, rid, at, op, args, links)
                i += 1
            if over: L.append('  ; final instruction read %d byte(s) past the record end' % over)
    return L

def walk(args):
    for a in args:
        yield a
        if isinstance(a, tuple):
            if a[0] == 'L':
                for k, t in a[1]: yield t
            else: yield from walk([y for y in a[1:] if isinstance(y, tuple)])

def const(v): return v[1] if isinstance(v, tuple) and v[0] == 'c' else None

def note(W, fn, ci, rid, at, op, args, links):
    """collect cross-reference facts for script_links.json"""
    where = {'file': fn[:-4], 'chunk': ci, 'rec': rid, 'at': at}
    links['opcount'][op] += 1
    for a in walk(args):
        if isinstance(a, tuple) and a[0] == 'R': links['calls'].append(dict(where, op=op, target=fname_of(a[1]), target_rec=a[2]))
    if op == 0x1c5: links['bgm'].append(dict(where, song=const(args[0]), arg=fv(args[0])))
    if op == 0x2eb: links['battle_bgm'].append(dict(where, song=const(args[0]), arg=fv(args[0])))
    if op == 0x1c4: links['se'].append(dict(where, se=const(args[0]), arg=fv(args[0])))
    if op in (0x204, 0x205): links['warps'].append(dict(where, kind='3d' if op == 0x204 else '2d', args=[fv(a) for a in args],
                                                       const=[const(a) for a in args]))
    if op in (0x10d, 0x10e, 0x10f, 0x2be): links['battles'].append(dict(where, op=op, args=[fv(a) for a in args]))
    if op in (0x171, 0x173, 0x2db, 0x2ea, 0x2ef): links['pictures'].append(dict(where, op=op, args=[fv(a) for a in args]))

def text_runs(W, fn, sc):
    """dialogue for text_dump: (key, text) per run, substitutions applied, codes as {tags}"""
    out = []
    for ci, recs in sc:
        for rid, cond, b, cont in recs:
            try: items = disasm(b, cont)
            except (ValueError, AssertionError): continue
            i = 0
            while i < len(items):
                at, kind, x = items[i]
                if kind in ('text', 'gaiji') or (kind == 'op' and (1 <= x[0] <= 8 or x[0] in TEXT_TAGS)):
                    t, j, nchar = render_text(W, items, i)
                    if nchar: out.append(('%s:c%d:r%02x:%04x' % (fn[:-4], ci, rid, at), t))
                    i = max(j, i + 1)
                else: i += 1
    return out

def script_files(D):
    return sorted(f for f in os.listdir(D) if re.match(r'(MS|ID)[0-9A-F]{4}\.BIN$', f, re.I))

# ---------------------------------------------------------------- map -> script links
# Map event records name the script in two bytes: +7 = MS file number, +8 = record id.
# 358e:7ae0 (action 3 handler, evt types with action 3) calls ov05:046e(7,8), which copies
# 0x89c0[7] and 0x89c0[8] into [0x312c]/[0x312e]; the message-window states hand that pair to
# 1603:a798(window,rec,file) -> 1603:a873 -> 1603:7372(ctx,rec,file) -> 1603:83ea -> 1603:857e(out,rec,file)
# (the same ABI the 1603:58ee "run script now" entry uses). The u16 at +12 (evt) / +15 (trm)
# is NOT the script: it is an offset inside the map buffer of this event's picture list.
EVT_SIZE, TRM_SIZE = 14, 17
SCRIPT_FILE_OFF, SCRIPT_REC_OFF = 7, 8
NO_ACTION = 3                              # unknown evt/trm type -> action 3 (358e:638e, 7a98+2*(3-1)=7ae0)
ALSO_SCRIPT = {0x7f}                       # action 6, but 358e:6221 loads (file,rec) the same way

def map_type_actions(D):
    """type -> action from the disc's own table at 45c2:0000 (lookup 358e:95a0; 4-byte entries, ffff ends)."""
    try: d = open(os.path.join(D, 'DDS98.EXE'), 'rb').read()
    except OSError: return {}
    p = 0x3800 + 0x45c2 * 16               # MZ header 0x3800 (maps.md); root image is seg*16 + off
    out = {}
    while p + 4 <= len(d) and d[p] != 0xff:
        out[d[p]] = d[p + 1]; p += 4
    return out

def map_script_refs(D, W):
    """Every M%.4x floor's evt_tbl/trm_tbl record that names a script, with the bytes it came from."""
    acts = map_type_actions(D); out = []
    for fn in sorted(f for f in os.listdir(D) if re.match(r'M[0-9A-F]{4}\.BIN$', f, re.I)):
        try: ch = G.decode(open(os.path.join(D, fn), 'rb').read(), 'M')[0]
        except Exception: continue
        if len(ch) < 8: continue
        nf = struct.unpack_from('<H', ch, 4)[0]
        if not nf or 6 + 2 * nf > len(ch): continue
        offs = [struct.unpack_from('<H', ch, 6 + 2 * i)[0] for i in range(nf)]
        for fi, fo in enumerate(offs):
            if fo + 0x38 > len(ch): continue
            sec = [struct.unpack_from('<H', ch, fo + 2 * i)[0] for i in range(13)]
            if min((x for x in sec if x), default=0) - fo < 0x38: continue   # old 0x27-byte header (maps.md)
            end = min(offs[fi + 1] if fi + 1 < nf else len(ch), len(ch))
            for kind, so, size, pic in (('evt', sec[4], EVT_SIZE, 12), ('trm', sec[7], TRM_SIZE, 15)):
                p = so; k = 0
                while so and p + size <= end and ch[p] != 0xff:
                    typ = ch[p + 2]; act = acts.get(typ, NO_ACTION)
                    if act == NO_ACTION or (kind == 'evt' and typ in ALSO_SCRIPT):
                        f, r = ch[p + SCRIPT_FILE_OFF], ch[p + SCRIPT_REC_OFF]
                        via = '358e:7ae0' if act == NO_ACTION else '358e:6221'
                        out.append({'map': fn[:-4], 'floor': fi, 'kind': kind, 'event': k,
                                    'type': typ, 'x': ch[p], 'y': ch[p + 1],
                                    'script_file': 'MS%04X' % f, 'script_rec': r,
                                    'script_rec_exists': bool(W.record(f, r)),
                                    'picture_block': struct.unpack_from('<H', ch, p + pic)[0],
                                    'evidence': '%s+7=file %02x, %s+8=rec %02x; %s -> ov05:046e(7,8)'
                                                ' -> 1603:a798 -> 7372 -> 857e' % (kind, f, kind, r, via)})
                    p += size; k += 1
    return out

def main(D, outdir):
    os.makedirs(outdir, exist_ok=True)
    W = World(D)
    links = {'calls': [], 'bgm': [], 'battle_bgm': [], 'se': [], 'warps': [], 'battles': [], 'pictures': [],
             'errors': [], 'opcount': Counter()}
    nrec = 0; unknown = Counter()
    for fn in script_files(D):
        sc = W.script(fn)
        nrec += sum(len(r) for c, r in sc)
        L = listing(W, fn, sc, links)
        with open(os.path.join(outdir, fn[:-4] + '.txt'), 'w', encoding='utf-8') as f:
            f.write('; %s  %d chunk(s)\n' % (fn, len(sc)) + '\n'.join(L) + '\n')
    # 0x100 and every op > 0x2fe are the dispatcher's default handler (1603:6f1c, no operands): 0x100 is
    # emitted as padding, 0x300+NN comes from the 1d prefix (never in the table), 0x4xx is a raw data byte
    # >= 0x20 that the fetch loop dispatches. None of them is an unplaced opcode.
    for op, n in links['opcount'].items():
        if op != 0x100 and op <= 0x2fe and op not in FMT and op not in W.names: unknown[op] += n
    links['opcount'] = {'%03x' % k: v for k, v in sorted(links['opcount'].items())}
    links['unknown_opcodes'] = {'%03x' % k: v for k, v in unknown.items()}
    links['missing_dict'] = {'%d:%02x' % k: v for k, v in W.missing.items()}
    # operand meanings proven from the handlers (see scripts.md; the Japanese opcode names come from ET7F00)
    links['op_operands'] = {
        '1c4': {'args': ['se'], 'note': 'SE number, 1-based into SE000.BIN (1..114). 1603:66b4 -> ov15:00f2 '
                                       '-> ov15:071e: [0x71b2]=1 (fn), [0x71b3]=n, sent as a 2-byte driver '
                                       'command (audio.md fn 1: entry = table + (n-1)*6). 0 would read before '
                                       'the table.'},
        '1c5': {'args': ['song'], 'note': 'BGM 0..0x17 (24 songs); <0 stops, >=0x18 is ignored (ov15:00b8). '
                                          'File = SB%.3x.BIN, or SM%.3x.BIN when the MIDE MIDI driver (int 58h) '
                                          'is resident: ov15:00b8 -> 0x2d4 -> 0x100 open(type 5 = sm%.3x) if '
                                          '[0x14e0]==1, else 0x2d4 returns 0 -> 0x6c8 -> 0x50c open(type 6 = '
                                          'sb%.3x). Song number is the file id in both cases.'},
        '204': {'args': ['map', 'floor', 'x', 'y', 'dir'],
                'note': '3D warp/map change. 1603:c54c -> 358e:708e stores the 5 values in [0x8600..0x8608]; '
                        '358e:753a applies them: 358e:597c(map,floor) opens m%.4x (type 3) and picks the floor, '
                        'x/y -> [0x9954]/[0x9956], dir -> [0x9958] (0..3; -1 derives it from the target cell, '
                        '358e:7d04). Checked against maps.json: 1254/1265 constant uses land inside the target '
                        'floor (the other 11 only exceed it and rely on the torus wrap), all 1265 have dir 0..3; '
                        'the swapped (x,y) order fits only 864.'},
        '205': {'args': ['screen', 'x', 'y'],
                'note': '2D-map position (not a map change). 1603:c58e -> 7b1:0210 = ov42:0008: [0x38b4]=screen; '
                        'scroll position [0x38b0]/[0x38b2] = ov41:0000(screen) + (x,y), where ov41:0000 maps a '
                        'screen index to (((i/2)%8)*288, (i/2)/8*200). screen is a 2D-map page index, not an M '
                        'file (23 of the 74 constant uses have no matching M file); all 74 uses have '
                        '0<=x<288 and 0<=y<200.'}}
    links['map_scripts'] = map_script_refs(D, W)
    links['map_scripts_note'] = ('evt record +7 = MS file number, +8 = record id (action 3, and type 0x7f); '
                                 'trm record +7/+8 likewise. +12 (evt) / +15 (trm) is a map-buffer offset of '
                                 'the picture list, not the script. See scripts.md.')
    with open(os.path.join(outdir, 'script_ops.json'), 'w', encoding='utf-8') as f:
        json.dump(links, f, ensure_ascii=False, indent=1)
    s = '%d files, %d records, %d decode errors, %d unknown opcode uses, %d missing dictionary refs' % (
        len(script_files(D)), nrec, len(links['errors']), sum(unknown.values()), sum(W.missing.values()))
    open(os.path.join(outdir, 'summary.txt'), 'w', encoding='utf-8').write(s + '\n' + '\n'.join(links['errors']) + '\n')
    print(s)
    selftest(W)
    return W, links

def selftest(W):
    # dispatch layout checks (values read from the disc's own tables)
    assert W.names.get(0x1c5, '').endswith('ＢＧＭ') and W.names.get(0x1d2) == '￥人名', 'ET7F00 opcode names'
    assert disasm(bytes.fromhex('1f0107000400'))[0][2] == (0x101, [('str7', 0, ('c', 0))])
    assert disasm(bytes.fromhex('1803 00'))[0][2] == (0x18, [('J', 6)])
    assert disasm(bytes.fromhex('1f03090080020904ffff00'))[0][2] == (0x103, [('J', 0x0d), ('FL', [('F', 0x80, 2), ('F', 9, 4)])])
    assert W.dict_text(8, 0x28) == 'える'      # MS7F07 rec 28 = "える" (@辞書７ 28)
    acts = map_type_actions(W.D)               # disc table 45c2:0000 (358e:95a0)
    assert acts.get(0x79) == 3 and acts.get(0x7f) == 6 and acts.get(0x42) == 8 and acts.get(0x47) == 7, acts
    m = W.script('MS0001.BIN'); assert m and all(disasm(b, cont) for c, r in m for _, _, b, cont in r)

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
