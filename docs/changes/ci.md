# The suite runs on GitHub for every pull request and train

Branch `claude/ci`, stacked on `claude/live-update`. Label: facts (tooling; no value moves).
For `CLAUDE.md`: the repo map (`.github/workflows/ci.yml`, `backend/requirements-mac.lock`),
the "Running" section, and the notes on the Mac's venv.

## What to fold in

- **`.github/workflows/ci.yml` ("PR suite")** runs on every pull request into main, on every
  push to a `train/**` branch, and by hand. It reads nothing private and writes nothing: no
  secret, read-only permissions, every model key blank.
- **Two jobs.**
  - "as the Mac runs it": Python 3.9 with `backend/requirements-mac.lock`, the live app's own
    environment as pip lists it (Streamlit 1.50).
  - "as the scheduled run runs it": Python 3.11 with `backend/requirements.txt` (Streamlit
    1.68), what the refresh and the hosted app run.
- **What each job does that the hook could not.**
  - It downloads the book the last scheduled run published (`data-latest`), so every pull
    request that day is tested on one book.
  - It loads the pull request's seeds onto that book, as a refresh would, and prints what the
    load writes. A seed change is tested before it merges, not on main the next morning.
  - It starts the pull request's own API on that book and points the page tests at it. On the
    Mac those tests asked the live app.
  - The runner has node, so the Comps JavaScript tests run.
  - It lists what was skipped and why.
- **It does not gate a merge yet.** It runs beside the pre-push hook until the two have agreed
  for a week. Then it becomes the gate and the hook becomes a short fast lane.
- **`backend/requirements-mac.lock`** is refreshed only from the Mac's venv
  (`backend/.venv/bin/python -m pip freeze`) and is never installed into it.

## Cost

The repository is public, so standard GitHub-hosted runners cost nothing. A larger runner
would be billed: do not switch without the owner's word.

## Not in this change

- The value diff as a check (main against the pull request on the day's book, with the
  `facts` or `model` label enforced). Next.
- Running the suite in parallel (`pytest-xdist`). Unproven: it needs one paired run first.
- Making the check required. That is a repository setting, and the owner's to switch on.
