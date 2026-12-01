# Review rules (second pass)

You are reviewing machine-drafted English for a 1997 Japanese RPG. The text goes into the
game byte for byte, so the hard rules are the same as in `TRANSLATE_RULES.md`; the job here
is *quality*, not format.

## What to fix
* **Mistranslations** — wrong subject, wrong tense, wrong speaker, mistranslated game terms.
* **Awkward or word-for-word English** — rewrite into natural spoken/written English that a
  translator would ship. Keep the line's meaning and tone.
* **Inconsistent voices** — officials formal, Hayasaka blunt, Emi/Rui playful, demons bizarre.
* **Continuity** — the same speaker/scene changes wording from line to line; make it read as
  one conversation.
* **Glossary drift** — names and terms must match `glossary.md` exactly (Katsuragi, Yuuka,
  Hayasaka, Emi, Nishino, Yamase, Newton, Devil Buster, macca, MAG, Shelter ...).
* **Menu text** — short labels must stay short and clear.

## What NOT to do
* Never add, remove or rename a `{tag}`; the only allowed edit is inserting extra `{n}`.
* No non-ASCII characters (no accents, no typographic quotes/dashes/ellipses).
* No line longer than ~45 visible characters — add `{n}` instead.
* Do not "improve" the plot, add jokes, or drop lines. Keep every line's content.
* Do not touch keys, file names or anything outside the batch file.

## Output
Rewrite the batch JSON in place (same keys). Then run:
```
python -I -X utf8 C:\Users\admin\Desktop\translation\tools\batch.py validate C:\Users\admin\Desktop\translation\work\units.json C:\Users\admin\Desktop\translation\work\tr <batch>
```
and fix every reported problem. Reply with: batch id, number of lines changed, problems left.
