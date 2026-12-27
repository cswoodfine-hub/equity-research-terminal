# The slot does not wait for a lock its own caller holds

Branch `claude/slot-guard`. Label: facts (tooling; no value moves). For `CLAUDE.md`, the bullet
on the suite slot in "Running".

- `tools/slot` goes straight on when a process above it is a `lockf` of the slot's own lock,
  as it already did when `ER_SUITE_SLOT` was set. lockf runs its command only once it holds the
  lock, so an ancestor lockf of that file means the slot is already the caller's.
- Why: since the hook takes the slot itself (live 27 Dec 16:38Z), a push wrapped by hand in
  `lockf -k <the lock> git push` without `ER_SUITE_SLOT` reached `tools/slot` inside the hook
  while its own wrapper held the lock, and would have waited for ever, with every suite on the
  Mac behind it. STREAMS.md warned of it; this removes the trap.
- A lockf of any other file above it is no reason to skip the slot.
