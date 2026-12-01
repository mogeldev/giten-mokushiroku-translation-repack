# Translation rules (read before translating)

You are translating the PC-98 RPG **Giten Megami Tensei: Tokyo Mokushiroku** (ASCII, 1997)
into English for a data patch. Your output is inserted byte-for-byte into the game's text
files, so the format rules are absolute.

## Input / output
* Input: a JSON object `{key: japanese_text}` — one game "text run" per key.
* Output: a JSON object with **exactly the same keys**, values = English translation.
* Keys are opaque: never change, add or drop them.

## Control tags
The text contains inline control tags in curly braces, e.g.
`{name}`, `{/name}`, `{narr}`, `{/narr}`, `{n}`, `{page}`, `{wait:1,1}`, `{str:str7(0,#-1)}`,
`{dict8:65!}`, `{gaiji:eb9f}`, `{chartime:#15}`, `{color:#5}`.

* Keep every tag **exactly as written and in the same order**. Never add, remove or rename
  tags. The only exception: you may insert additional `{n}` line breaks anywhere you want.
* `{n}` = line break, `{page}` = new page (keep it where it is).

## Characters and width
* **ASCII only**: no accented letters, no full-width characters, no typographic quotes,
  dashes or ellipses. Use `"..."`, `-`, `'`, `"`.
* Keep each visible line at most **45 characters**; split long sentences with `{n}`.
* Menu entries stay as short as the Japanese menu; do not add explanations.

## Content
* Read `C:\Users\admin\Desktop\translation\glossary.md` for fixed names and terms.
* Keep numbers, printf formats like `%d`, and already-English words (`OK`, `MAG`) unchanged.
* 1997 Japanese RPG register: the protagonist is a young man, Nishino/Hayasaka speak
  bluntly, Emi and Rui are playful, officials speak formally. Demons are weird and rude.
* A batch is in game order: read it as one scene and keep the speakers consistent.

## Checks
After writing the file run:
```
python -I -X utf8 C:\Users\admin\Desktop\translation\tools\batch.py validate C:\Users\admin\Desktop\translation\work\units.json C:\Users\admin\Desktop\translation\work\tr <batch name without .json>
```
Fix every reported problem. Then reply with the number of keys and any open questions.
