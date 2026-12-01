# Translation rules — names and short descriptions (ET / P)

This is the table text of **Giten Megami Tensei** (PC-98, 1997). Values are item names,
item descriptions, skill names, skill descriptions, place names, map labels, and unit
(demon / character) names. They are written into fixed game fields, so length matters.

## Field limits (hard)
| key prefix | what | max length |
|---|---|---|
| `ET0001:NNN:n` | item name | 20 chars |
| `ET0001:NNN:d` | item description | 52 chars, one line |
| `ET0004:NNN:n` | skill/spell name | 16 chars |
| `ET0004:NNN:d` | skill description | 40 chars, one line |
| `ET0010:...` | area/shelter name | 25 chars |
| `ET0101:...` | map object label | 18 chars |
| `PN:P2xxx` | unit name (demon or character) | 15 chars |

* ASCII only — no accents, no full-width characters, no typographic punctuation.
* Item and skill descriptions are one short sentence, no line breaks, no trailing period
  needed. Match the tone of the Japanese: practical and terse.
* Demon names: use the standard English MegaTen/localised name for the myth (ピクシー =
  Pixie, ケルベロス = Cerberus, ジャックフロスト = Jack Frost, デカラビア = Decarabia ...).
  If a demon is Japanese folklore, use the romanised name (e.g. 一反木綿 = Ittan-momen).
* Character names: "Given Family" order for `PN:` entries (e.g. 相馬雪彦 = Yukihiko Souma);
  they are templates, keep them faithful.
* Place names use the glossary (`Hatsudai Shelter`, `Harajuku Shelter`, `Shinjuku`,
  `Tokyo Metropolitan Government Building` = 都庁, ...). Map labels: `Exit`, `Up stairs`,
  `Down stairs`, `Elevator`, `Terminal`.
* Read `C:\Users\admin\Desktop\translation\glossary.md` first.

## Output
Write a JSON object with exactly the same keys as the input file, values = ASCII English.
Check with:
```
python -I -X utf8 C:\Users\admin\Desktop\translation\tools\batch.py validate C:\Users\admin\Desktop\translation\work\units_misc.json C:\Users\admin\Desktop\translation\work\trmisc <batch>
```
