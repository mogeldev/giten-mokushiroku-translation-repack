# Fixed: title music kept playing in-game (MIDI)

Status: **fixed** by `tools/mide.py` (applied automatically by `patcher.py`).

## Symptom

With MIDI music the title theme kept ringing after `NEW GAME`, into the shelter and the
first dialogue. FM-only (no `MIDE.DRV`) did not have the problem but sounds worse.

## Cause

`MIDE.DRV` is the game's MPU-401 driver (ports `E0D0/E0D2`, API on `INT 58h`).
To silence the synth it sends, per channel:

* reset / before every new song (fn 0, `cs:02EE`): `Bn 7C 00` - **Omni Off**
* stop (fn 2, `cs:03ED`): `Bn 7B 00` - **All Notes Off**

A Roland SC-55 treats Omni Off as "all notes off"; the Windows GS synth that DOSBox-X
uses does not, and All Notes Off never releases notes held by the sustain pedal. So the
last notes of the title theme stayed on.

## Fix

`tools/mide.py` appends a 74-byte routine to the driver that sends for all 16 channels
`Bn 40 00` (Sustain Off), `Bn 78 00` (All Sound Off) and `Bn 7B 00` (All Notes Off), and
replaces both silencing loops with a call to it. The resident size in the init code is
moved past the new routine. The game binary is not touched.

Verified in DOSBox-X: title theme plays over MIDI and stops at NEW GAME.

The boot floppy stays original (MIDI on). `patcher.py --fm-only` still builds a floppy
without `MIDE.DRV` for players who prefer the FM sound.
