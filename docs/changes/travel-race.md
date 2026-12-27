# The travel push builds on the branch the remote holds

Branch `claude/travel-race`. Label: facts (plumbing; no value moves). For `CLAUDE.md`, section
"The Mac's book follows the published one, and its hand work goes up", after the sentences on
the hourly travel push.

## What to fold in

- The travel push (`one_writer.push`) asks the remote first whether `mac-edits` exists
  (`git ls-remote`). No answer is no push: the hour is skipped and the watch's line says why
  (`travel: not pushed: git ls-remote exited 128: ...`). It never reads a silent remote as a
  branch that does not exist yet.
- It fetches the branch into its own tracking ref (`refs/remotes/origin/mac-edits`) with
  `--no-write-fetch-head` and reads the parent from that ref. It pushes with
  `--force-with-lease` naming that parent, so a branch that moved in between is refused by the
  remote and never overwritten.
- Nothing the app runs reads or writes `FETCH_HEAD` in the live checkout any more. The pulse
  fetch at every app start (`fetchers/news_pulse.from_branch`) also fetches into its own
  tracking ref without it. `research/edge/daily_log.py` still runs a plain `git fetch origin
  main` there once a day; that is harmless now and is stream S1's file.
- The pre-push hook runs nothing when git hands it no ref. git gives the hook one line for each
  ref it is about to send, and none for a ref it has already refused (no fast-forward, a stale
  lease) or one the remote already holds. A push that will send a ref still runs the suite.

## Why

On 2026-12-26 at 20:33 UTC the push fetched `mac-edits` and read its parent from `FETCH_HEAD`.
Another fetch in the live checkout wrote main's tip there in between. The commit (`38f3ee3f`)
was built on main (`796fb7a0`), git refused it as no fast-forward before the hook ran, the hook
was handed no ref, read that as "not a data/mac push" and ran the whole suite inside the watch
for 27 minutes. `mac-edits` stood at 08:17 UTC until the next morning.

## What the hook receives, measured on git 2.54

| Push | Lines the hook gets | Result |
|---|---|---|
| A commit git can see is no fast-forward (the remote's tip is known here) | 0 | refused; the old hook ran the suite |
| A commit whose lease is stale (`--force-with-lease`, the branch moved) | 0 | refused ("stale info") |
| A ref the remote already holds | 0 | nothing sent; the old hook ran the suite |
| A commit onto a tip this clone has never fetched ("fetch first") | 1 | refused after the hook |
| A branch deletion | 1 (`(delete)`, zeros for the local commit) | sent; the suite still runs |

A branch deletion still runs the whole suite. That is left as it is here.

## Not done

- `fetch.writeFetchHead` is not a git setting (git 2.54 lists none), so the live checkout
  cannot be told to stop writing `FETCH_HEAD` altogether. The fix is that nothing reads it.
- What wrote main's tip into `FETCH_HEAD` at about 20:33:4x on 26 Dec is still not known.
