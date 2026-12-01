Giten Megami Tensei: Tokyo Mokushiroku - translation repack
===========================================================

This package contains NO game data. You need your own copy of the PC-98 release
(the hard-disk image and the boot floppy disk image).

1. Put your two images anywhere you like (or in the game\ folder).
2. Start GitenLauncher.exe.
3. Pick the language, select your HD image (HD.hdi) and the boot floppy (FD.fdi).
4. Press "Patch & Play". The launcher writes a patched copy to out\, stages it next to
   the bundled DOSBox-X and starts the game.

"Play patched" starts the game again without re-patching.

Controls (from the original PC-98 manual)
- Mouse: left click = select / confirm / next message, right click = cancel / leave a screen.
- 3D dungeon, numeric keypad: 8 forward, 2 back, 4 / 6 side-step left / right,
  7 or 1 turn left, 9 or 3 turn right, 5 turn around.
- Street map: left click a road to walk there (click again to stop); a red dot in a white
  frame is a building entrance.
- TALK: press TALK, then click the demon. Other people: just click them.
- Click a character in the party window to open the command keys (FIGHT, TALK, ITEM, MAGIC,
  DDS, CHNGE, SYSTEM, MAPING, STATUS). Battles run in real time.
- Quit with SYSTEM -> quit game. Do not reset the emulator while the game runs.
- DOSBox-X: F11+F = fullscreen on/off, Ctrl+F10 = capture / release the mouse.

Requirements: Windows 10/11 x64 - nothing else to install. The launcher is a single
self-contained exe (.NET 8 runtime included), and Python is included in python\ (the
official embeddable Python 3.12, licence in python\LICENSE.txt).

Notes
- The patched image is written to out\ and is the only copy of your data that changes.
- WARNING: your savegames are stored inside that patched image (one per language).
  Deleting it, or patching again, erases them.
- The game's fonts are ASCII + kana, so the English translation uses ASCII only.
- Emulator: DOSBox-X (GPLv2), see emulator\ for its source and licence.

Credits
-------
English fan translation (base text): Sneikkimies - https://www.romhacking.net/community/8677/
Gap fills, tools, MIDI fix and launcher: giten-mokushiroku-translation-repack

