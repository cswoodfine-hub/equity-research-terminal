# claude/seed-visibility

For `CLAUDE.md`, with the notes on seeds and run health. Label: facts. No value moves.

- **Seed rows left out of the book are named** (`backend/seed_check.py`).
  - On 27 Dec, 10 seed files (236 rows) loaded nothing and 7 corrections were withheld, and the refresh
    kept only the count it wrote (accuracy swarm SM-2).
  - Two registers say what is known: `data/unloaded_seed_files.txt` (it already existed) and the new
    `data/withheld_seed_rows.csv` (the 7 of 27 Dec: Roche's Wilserdly cost rows and Johnson & Johnson's
    ramantamig).
  - A file counts as loading nothing only where the book holds assets for its company. In an unbuilt
    book every file loads nothing, and none of them says a name is wrong.
- **Run health carries them** in `detail.health.seeds`. The line says "seeds left out: N files, M
  corrections" while any is left out. Only one the registers do not list makes the run abnormal.
- **Book and data** has a tile, "seed rows left out of the book, none new". It lists them all and is
  amber only on a new one.
- **The check for a branch:** `python backend/seed_check.py CLONE` loads this checkout's seeds onto a copy
  of a book and exits 1 on a new orphan file or a new withheld row. It refuses the live book. This is the
  check S0's CI runs on a pull request: the hook tests the day's book, and a PR's seed rows reach a book
  only at the next refresh.
- **When the book takes a withheld value** (`assumptions.save` with a reason, or an adoption in
  `data/seed_row_adoptions.csv`), or a file is fixed: take its row out of the register. The check says
  which rows no longer hold.
