#!/usr/bin/env python
"""Fix hanging MIDI notes in MIDE.DRV (the game's MPU-401 driver).

The driver silences the synth with "Omni Off" (Bn 7C 00) on reset/new song and with
"All Notes Off" (Bn 7B 00) on stop.  A Roland SC-55 treats Omni Off as all-notes-off,
the Windows GS synth DOSBox-X talks to does not, and All Notes Off never releases notes
held by the sustain pedal -> the title theme keeps ringing into the game.

Patch: a new routine appended to the driver sends, for all 16 channels,
Sustain Off (CC64=0), All Sound Off (CC120) and All Notes Off (CC123) through the MPU's
"want to send data" command; the reset (INT 58h fn 0, also run before every new song)
and stop (fn 2) loops call it.  The driver's resident end is moved past the new code.

  python mide.py <MIDE.DRV in> <MIDE.DRV out>
"""
import struct, sys

SEND_CMD, SEND_DATA = 0x47B, 0x48E          # existing helpers: ah = byte
HOOKS = (0x2F1, 0x407)                     # the two 16-channel loops, 29 bytes each
LOOP_LEN = 29
BREAK_AT = 0x5A0                            # mov word es:[bx+0Eh], 051Fh  (resident end)


def call(at, target):
    return b'\xE8' + struct.pack('<h', target - (at + 3))


def silence(base):
    out = bytearray(b'\x53\x51\xB7\xB0\xB9\x10\x00')      # push bx/cx; bh=B0; cx=16
    loop = base + len(out)
    for cc in (0x40, 0x78, 0x7B):                          # sustain off, sound off, notes off
        for op, arg in ((SEND_CMD, 0xD0), (SEND_DATA, None), (SEND_DATA, cc), (SEND_DATA, 0)):
            out += b'\x8A\xE7' if arg is None else bytes((0xB4, arg))   # mov ah,bh | mov ah,imm
            out += call(base + len(out), op)
    out += b'\xFE\xC7'                                     # inc bh
    out += bytes((0xE2, (loop - (base + len(out) + 2)) & 0xFF))   # loop
    out += b'\x59\x5B\xC3'                                 # pop cx; pop bx; ret
    return bytes(out)


def patch(data):
    d = bytearray(data)
    for at in HOOKS:
        assert d[at:at + 2] == b'\xB7\xB0' and d[at + LOOP_LEN - 2] == 0xE2, 'unexpected MIDE.DRV at %x' % at
    assert d[BREAK_AT:BREAK_AT + 6] == bytes.fromhex('26c7470e1f05'), 'unexpected init code'
    base = (len(d) + 15) & ~15
    d += b'\0' * (base - len(d))
    code = silence(base)
    d += code
    for at in HOOKS:
        d[at:at + LOOP_LEN] = call(at, base) + b'\x90' * (LOOP_LEN - 3)
    struct.pack_into('<H', d, BREAK_AT + 4, len(d))
    return bytes(d)


if __name__ == '__main__':
    src = open(sys.argv[1], 'rb').read()
    if b'\xB4\x78' in src[0x680:]:
        raise SystemExit('already patched')
    out = patch(src)
    open(sys.argv[2], 'wb').write(out)
    print('MIDE.DRV %d -> %d bytes' % (len(src), len(out)))
