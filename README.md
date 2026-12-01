# Giten Megami Tensei: Tokyo Mokushiroku — English patch & launcher

![Giten Megami Tensei: Tokyo Mokushiroku](art/keyart-16x9.jpg)

*偽典・女神転生 東京黙示録* (1997, PC-98) is a Japan-only dungeon-crawling RPG set in a Tokyo
wrecked by nuclear missiles and overrun by demons. This download patches it into English and
starts it with one click — patcher, emulator (DOSBox-X) and launcher included.

## Play it

**You need:** Windows 10/11 (64-bit) and **your own copy of the PC-98 game**: the hard-disk
image (`.hdi`) and the boot floppy image (`.fdi`). No game data is included.
The PC-98 version can be found on [My Abandonware](https://www.myabandonware.com/game/giten-megami-tensei-tokyo-mokushiroku-die)
(choose the **PC-98** release, not the Windows one).

1. Download `giten-mokushiroku-v1.0.zip` from [Releases](../../releases) and unzip it anywhere.
2. Start **`GitenLauncher.exe`** (nothing to install; Windows may warn because it is unsigned).
3. Pick a language, select your two images (or drop them into `game\` as
   `Giten Megami Tensei HD.hdi` / `Giten Megami Tensei Boot FD.fdi` and they are found automatically).
4. Press **Patch & Play**. It takes a minute or two. Next time the image boxes are gone and the
   same button starts the game directly.

Your originals are never modified; the patched copy goes into `out\`.

**Languages:** both are Sneikkimies' English fan translation with the lines it left in Japanese
filled in by an AI — *Deepseek v4.1 Flash* or *Haiku 5.5*. Try the other if a passage reads oddly.
The text is ASCII only, because the game's font has just ASCII and kana.

**Launcher options:** picture filter, *Keep 4:3*, *Fullscreen*, and music (MIDI, FM or off — pick FM if
MIDI is silent). *Copy log* helps when reporting a failed patch.

## Controls

The game is **mouse-driven**; the numeric keypad only moves you through dungeons.

| Where | Input | Action |
|---|---|---|
| Everywhere | Left / right click | Select, confirm, next message / cancel, leave a screen |
| 3D dungeon | Keypad `8` / `2` | Step forward / back |
| 3D dungeon | Keypad `4` / `6` | Side-step left / right |
| 3D dungeon | Keypad `7`, `1` / `9`, `3` | Turn left / right |
| 3D dungeon | Keypad `5` | Turn around |
| Street map | Click a road | Walk there (click again to stop); a red dot in a white frame is an entrance |
| Party window | Click a character | Opens its command keys |
| Demons | `TALK`, then click the demon (people: just click them) | Negotiate |
| Street-map fight | `ESCAPE` or the U-turn arrow | Flee |

Command keys: `FIGHT`, `TALK`, `ITEM`, `MAGIC`, `DDS` (call / return / purge allied demons),
`CHNGE` (party order, slots 1-3 front, 4-6 back), `SYSTEM` (mapping options, **quit game**),
`MAPING`, `STATUS`. Battles run in **real time**.

Emulator: `F11`+`F` fullscreen, `Ctrl`+`F10` capture / release the mouse.

## Saving — please read

- Quit with **`SYSTEM` → quit game**. Resetting or killing the emulator mid-game can corrupt the image.
- **Savegames live inside the patched image** in `out\`. Deleting it, or patching again, **erases them**.
  Each language has its own image and its own saves.

## Credits

English fan translation: **Sneikkimies** — <https://www.romhacking.net/community/8677/> ·
gap-filling translations, tooling, MIDI fix and launcher: this repository ·
emulator: [DOSBox-X](https://dosbox-x.com/) (GPLv2). Game © ATLUS / ASCII; unofficial fan project, no game data included.
---

# For developers

Everything below is about building, extending and translating. Players can stop here.

**This repository contains no game data.** No ISO, no hard-disk image, no extracted
graphics, scripts or text of the original. The patcher takes *your* `Giten Megami Tensei HD.hdi`
and writes a patched copy next to it. Extracted data and build output stay under `work/` and are git-ignored.

### Status

| Area | State |
|---|---|
| Container / HD image access (`tools/hdi.py`) | done, FAT12 read+write, byte-exact round trip |
| Script text MS/ID (`tools/msfile.py`) | done: text runs in, English out, relative jumps recomputed, 217 files byte-identical when unchanged |
| ET item/skill tables (`tools/etfile.py`) | done, offset tables remapped, byte-exact round trip |
| ET names + map labels (`tools/etnames.py`) | done, byte-exact round trip |
| Unit names P (`tools/etp.py`) | done, 432 files, byte-exact round trip |
| Image build (`tools/patch_game.py`) | done: writes only changed files into a copy of the image |
| English translation | done: 22,423 script units, 2,749 table strings, 97 map/area names, 65 UI strings (`translation/en/`) |
| Map/area names (`tools/mapname.py`) | done: HUD name comes from the map header, replaced in place |
| MIDI fix (`tools/mide.py`) | done: patched MPU-401 driver releases all notes on stop (see `docs/AUDIO_ISSUE.md`) |
| Default party names | open, documented in `docs/KNOWN_ISSUES.md` (packed SJIS block in `DDS98.EXE`) |

Verified in DOSBox-X: English dialogue renders in the original message window, and a
length-changed rebuild keeps the script flow (jumps) intact.

### Build

Requirements: Python 3.12+ (stdlib only), your own `Giten Megami Tensei HD.hdi`.

```powershell
# 1. unpack your image once (creates work/disc, git-ignored)
python -I -X utf8 tools\hdi.py "Giten Megami Tensei HD.hdi" unpack DDS98 work\disc

# 2. build the patched image and the patched boot floppy (only changed files are rewritten)
python -I -X utf8 tools\patcher.py `
    --hd "Giten Megami Tensei HD.hdi" `
    --lang translation\en `
    --out "out\Giten Megami Tensei HD (EN).hdi" `
    --fd "Giten Megami Tensei Boot FD.fdi" `
    --out-fd "out\Giten Megami Tensei Boot FD (EN).fdi"
```

`patcher.py` also runs the structural gate (`tools/mscheck.py`): every rebuilt script is
re-decoded and every relative jump must land on an instruction boundary, otherwise the build
aborts.

Then mount the patched HD together with your boot floppy in DOSBox-X (see
`release/dosbox-x.conf`).

### Launcher

`GitenLauncher.exe` is the player-facing entry point:

1. lists the languages found under `translation/<code>/` (`meta.json` gives the display name),
2. asks for your own HD image and boot floppy,
3. runs the patcher (`tools/patcher.py`) into `out/`, stages the images next to the bundled
   DOSBox-X (hard link, so nothing is copied) and starts it with `emulator/dosbox-x.conf`.

Build it with `dotnet build Launcher\Launcher.csproj -c Release` (net8.0-windows, WPF,
no NuGet). `GitenLauncher.exe --selftest` patches and stages without showing the window —
useful to check a package.

The patcher needs Python 3.12+; if a `python\python.exe` sits next to the launcher, that
interpreter is used instead of the one in `PATH`.

### Fan translation as base

`translation/en/base.bps` is the English fan translation by **Sneikkimies**
([romhacking.net profile](https://www.romhacking.net/community/8677/); BPS patch against the same
HD image, CRC32 `821888C0`). See `translation/en/CREDITS.md`. `patcher.py` applies it automatically: the fan text has priority, and every line it
left Japanese (or half Japanese) is filled from `translation/en`. `tools/fanbase.py` also
repairs script chunks whose jumps the fan patch broke, or rebuilds them from the original
and re-applies the fan lines as text. A language folder without `base.bps` is patched from
our translation alone.


### Emulator

The package ships a DOSBox-X build that matches the game's PC-98 requirements and adds the
AI debug bridge used during development. The source lives in the `dosbox-x/` submodule —
a fork of [pmanyeh/dosbox-x](https://github.com/pmanyeh/dosbox-x), branch `ai-mcp-bridge`
(the fork of the DOSBox-X build used by the [DOSBox-X MCP debugger](https://github.com/pmanyeh/DOSBox-X-MCP-Debugger)).

```powershell
git submodule update --init --depth 1
.\build-emulator.ps1          # needs VS 2022 C++ build tools; stages emulator\
```

DOSBox-X is **GPLv2**. If you redistribute a build, ship the source (this submodule, or a
link plus a written offer), `COPYING`, and the exact commit you built.

`release/dosbox-x.conf` is the PC-98 configuration the launcher hands to DOSBox-X: it mounts
`Giten Megami Tensei HD.hdi` on drive 2 and boots `Giten Megami Tensei Boot FD.fdi`, both
staged next to the executable. `boot`/`imgmount` resolve relative to the program directory,
not the working directory — that is why the launcher links the patched image there.

### Translation layout

```
translation/<lang>/
    scripts.json   MS/ID text, keyed "MS0017:c00:r02:0092" (file:chunk:record:offset)
    tables.json    items, skills, area names, map labels, unit names
    glossary.md    fixed names and terms for that language
    RULES.md       translation rules (ASCII, tag order, line width)
```

Keys are location-based, so a new language is a new folder with the same keys.
`tools/batch.py` splits work into batches, validates translations (keys, ASCII, tag order)
and merges them.

