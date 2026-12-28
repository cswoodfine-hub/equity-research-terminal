# The live update reads its own book copies as immutable files

- `tools/live_update.py` reads the assumptions of its own copies of the live book with
  `immutable=1` (`assumption_rows(path, copy=True)`). sqlite's backup keeps the live book's
  WAL mode, and once the last connection to a copy closes its -shm file goes too; a WAL
  book with no -shm beside it cannot be opened read-only. The first live update with seed
  files (28 Dec, train 5) stopped in `check` on exactly that, before anything was changed.
  A copy with pages still in a -wal beside it is refused rather than read short. The live
  book itself is read as before: the running app holds it open, so its -shm is there.
