# Known limitations

## Default party names stay Japanese

The hero and his companions are named in `DDS98.EXE` as packed, NUL-terminated Shift-JIS
strings (default name block at file offset `0x4EA68`, 132 bytes for 25 strings, addressed by
the code through DS immediates such as `push 0x22E0`). The block is fully packed, so an
English name cannot be longer than the Japanese one without moving the following strings,
and the English names together need ~184 bytes instead of 132.

Result: dialogue that prints the hero name (`{str:str7(0,#-1)}`) shows `葛城史人`.

Fixing it means relocating the block into free space of that data segment and repatching the
~50 `push imm16` references, then checking every screen that prints a party name (dialogue,
status, save screen, shop). Not done yet - deliberately parked, because a mistake here
corrupts the EXE.

Everything else is translated: 22,423 script units, 2,749 table strings (items, skills,
races, areas, map labels, unit names), 97 map/area names in the HUD, 65 UI strings.

## Records that keep their Japanese text

The repacker refuses records whose relative jumps cannot be remapped safely (a jump that
ends up inside a rewritten text span) and leaves them untouched instead of producing broken
bytecode. 246 records in the English build are in that state; they are short
dictionary/verb-conjugation fragments. Verified by `tools/mscheck.py`: 0 structural
problems in the shipped image.

## MIDI title music

Fixed, see `AUDIO_ISSUE.md`.

## MAGC screen: no way out

Clicking the MAGC button shows the party list (name + HP/MP) and then does not react to
ESC, right click or clicks on the button strip. **This is not caused by the patch**: the
same happens with the untouched original image (verified side by side). It looks like the
list only advances when a row is left-clicked; documented here so it does not get blamed on
the translation.
