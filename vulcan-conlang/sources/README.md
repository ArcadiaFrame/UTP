# Sources for Vulcan

The library the Vulcan language draws on beyond `corpus/` (canon words, novel words, idioms). Add material in the
app (Workshop > Sources) or with `python3 utp/utp.py sources vulcan add <files> --tier canon`. When a model
proposes new Vulcan words (`utp.py expand vulcan ...`), passages from this library go into its prompt, and it cites them.

- `library.sqlite` and `files/` stay on this computer: they are not published (see `.gitignore`), so scripts,
  books and other copyrighted text are safe to add.
- `public/` is published with the language. A file named `canon-...`, `licensed-...`, `fan-...` or `science-...`
  takes that tier; any other name is `author` (Arcadia's decisions). They are indexed automatically.

Tiers: author (Arcadia's decisions) > canon > licensed > fan; science makes choices plausible.

## What is in `public/`

| File | Tier | What it covers |
|---|---|---|
| `xenology-decisions.md` | author | The controlling decisions of 18 Nov 2026 (temperature, fertility, pon farr, anatomy, the healer's link, the 12,000-entry target). Overrides the other files where they differ. |
| `vulcanoid-species-bible.md` | author | Physiology, blood, population lineages, nerves and the meld, pharmacology, senses, reproduction and andrology (clinical), psychology, the body in culture, the Classical sweet rite |
| `history-and-culture.md` | author | History read as the victors' history, the pre-Surak Houses, the exodus, culture and dissent |
| `canon-telepathy-and-bonds.md` | canon | The canon catalogue of touch telepathy, melds, katra, bonds, the telepathic spectrum and Spock's hybridism, with episodes |

These are public copies of reference pages from Arcadia's writing project, with story-specific material
(characters and plot from his fiction) left out.
