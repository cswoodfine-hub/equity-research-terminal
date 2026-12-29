# claude/project-thread-966gy7: Key insights fills in by itself after a restart

Label: facts (display only; no company's value moves)

- On 2026-12-29 Pfizer's first load after a restart read "No value: the rating did not load; reload in a minute" and stayed that way until the page was refreshed, with the API already answering. Two causes, both in `frontend/streamlit_app.py`:
  - The frame's own question ("ask again") is a fragment rerun, and Streamlit runs it only when the whole app has finished. Just after a restart the tabs after this one can take minutes.
  - The run that answered it waited for every read, so the slowest (`breakpoints`, over three minutes cold on the cloud machine) held back a value that was ready.
- Now a read not back in 8 seconds keeps going in the session and is never asked for twice while it runs. The page is drawn without it. In the same run it waits up to 90 seconds for the value, the forecast and the dated events (`_KI_FIRST`) and is drawn again when they land. The rest fill in one by one as they land, and what has landed is kept.
- A figure still on its way says so: the call reads "Working it out", and the note, the bridge, the lists and the news each say they are still being worked out. "Did not load" is kept for a read that failed.
- Checked by running the old and the new app side by side against an API slowed to give the value at 60 seconds and the breakpoints at 130: `test_the_page_draws_each_slow_read_as_it_lands_and_asks_for_none_twice` holds the reads.
