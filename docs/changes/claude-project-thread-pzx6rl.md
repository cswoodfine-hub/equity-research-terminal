# claude/project-thread-pzx6rl: a passcode in front of the Holdings tab

For `CLAUDE.md`, with the notes on the frontend. Label: facts. Display only: nothing that values a
company changes and nothing under `data/`, so all 76 values are the same before and after.

- **The Holdings tab asks for a passcode** (`frontend/holdings_lock.py`, called first by
  `holdings_view.render`). The check runs in the Streamlit server: until the code is given the tab makes
  no call to `/portfolio/*` and sends the browser nothing. Any device on the network that can open port
  8501 could read the account before this.
- **The passcode is never in the repository, which is public.** A salted hash is kept in
  `backend/cache/holdings_lock.json`, which git ignores, readable by its owner alone. A hash of a short
  code can be undone in seconds by whoever holds it, so the hash is never committed either.
- **With no passcode on file the tab stays locked.** After merging, set it once on the Mac, in the live
  checkout: `python3 frontend/holdings_lock.py set`. No restart is needed for a later change of passcode;
  pages already open lock themselves.
- **It locks again** after ten minutes without use of the app, on the Lock button, and on a reload.
- **Wrong tries are counted for everyone together.** After every fifth nobody can try for 30 seconds, then
  twice as long each time up to 15 minutes. A restart of the app clears the count.
- **What it does not do.** Someone signed in to the Mac can still ask the API on port 8000, which listens on
  the Mac alone. The page is plain HTTP, so a passcode typed on another device crosses the home network
  unencrypted. Keep `CHAT_ALLOW_PORTFOLIO` unset: with it, the Ask tab reads the holdings without a passcode.
- A test holds that no other page of the frontend reads `/portfolio/*`.
