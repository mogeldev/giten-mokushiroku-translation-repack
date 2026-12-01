# Patch project — state and plan

Goal: full English translation patched into the original PC-98 game (HD image here).

## Done and verified
* `tools/hdi.py` — FAT12 read/write of `Giten Megami Tensei HD.hdi` (1024-byte sectors,
  partition at 0xD600, 8 KB clusters, 1553 entries in `\DDS98`, ~218 free clusters).
* `tools/msfile.py` — MS/ID script text: extracts one unit per text run (dictionary calls
  inlined, `{dictN:RR!}` bytecode calls kept, `{n}/{page}/{gaiji}` free tokens), rebuilds
  chunks, recomputes **every relative jump** chunk-wide. Selftest: 217 files, byte-identical.
* `tools/etfile.py` — ET0001 items + ET0004 skills names/descs, u16 offset tables remapped.
  Selftest byte-exact; 744 + 309 records located.
* `tools/etp.py` — P unit names (16-byte field), 432 files, selftest byte-exact.
* `tools/patch_game.py` — build the image from a disc dir + translation files.
* Verified in DOSBox-X: English text renders in the original message window, and a
  length-changed rebuild keeps the script flow correct (`work/shots/english_intro_probe.png`).

## Running
* `work/units.json` — 22,423 units (617k Japanese chars), 2,285 full / 138 frag.
* `work/batches/b000..b112.json` — 200 units each.
* `work/tr/bXXX.json` — translations, validated by `tools/batch.py validate`.
* Workflow `giten-translate-ms`, waves of 7 subagents.

## Next
1. Finish the first translation pass (113 batches).
2. **Quality pass** (user wants quality over speed): 113 review subagents, one per batch —
   read source + translation, fix mistranslations/awkward lines, keep every tag and the
   ASCII/45-column rules, re-validate. Then a global consistency check on names/terms.
3. ET name lists (ET0010 areas, ET0101 map labels done in `tools/etnames.py`), ET0000
   race/personality names, ET0018 story points, P names, EXE strings.
4. Final build + full verification in DOSBox-X (title → intro → menus → shop/inventory).

## Space budget (measured)
Partial build (8 batches, 1600 units, 25 files): +22 KB payload, free 1.76 MB. Extrapolated
full run ≈ +300–350 KB, so the image has room.

## EXE strings / party names
* `tools/exefile.py` patches NUL-terminated UI strings in the root image. A string may grow
  into the zero padding after it (slot = bytes to the next non-zero byte). 65 player-visible
  strings are translated (`work/exe_en.json`): status names (≤6 chars), stat labels, menu
  labels, door/attitude messages. Verified: the patched EXE differs from the original in
  exactly 69 ranges / 467 bytes, all inside the string slots.
* Party default names (葛城/史人 block) still Japanese: 4-byte slots, and the offsets are not
  stored as plain immediates in the file, so a relocation needs the overlay analysis.
  Players can rename characters in game.


## Known limits
* ASCII only (the game's fonts have ASCII + kana, no accented Latin).
* Auto-wrap: keep lines <= ~45 chars; the message window wraps at ~50.
* Free space in the image: 1.78 MB; MS files grow ~+500 KB, ET descs ~+30 KB.
