# The research scorers cut at the day of the event (branch `claude/s1-event-day-cut`)

For `CLAUDE.md`, under "A probability is shown with its precision, and a stake is not an
edge", beside the line on `call_log` dating gates by the event (audit W7-04). Stream S1,
accuracy plan task 8; swarm finding SC-5 of 2026-12-26. Label: facts. Research scripts
only: nothing the terminal values or shows reads them.

- `research/edge/ledger_io.outcomes` and `in_force` are the one rule every research scorer
  uses: an event is dated as `call_log` dates it (the standing resolution's event day,
  and for a registry-read result no later than the trial's own due date), and a forecast
  counts only where it was logged strictly before that day.
- Step 5 (`shadow_step5.score`) cut at the time the book resolved the row, and step 10b
  (`forecast_set.score`) at the catalyst's last change, which any later edit moves. A row
  logged after the news and before the book caught up counted as a forecast of it. On the
  ledgers to 27 December, step 5 counted five resolved gates and three were of that kind:
  Biogen's Phase 3 (result 3 December, row logged 7 December, resolved 12 December),
  Summit's HARMONi-3 cohort (30 November, 7 December, 8 December) and J&J's Inlexzo (a
  result of 7 October 2024 the book resolved on 10 December 2026). Two remain, and none
  is a Phase 3, so the count toward the first registered look (50) is 0, not 2.
  Step 10b scores the same two events under either cut today.
- Both scorers report `logged_too_late`: resolved events with no row before their day.
- The registered text already said "before the day of its result". The correction is
  recorded in `research/edge/PREREGISTRATION.md` with the amendment of the value call.
- The daily research run (`research/edge/daily_log.py`, 10:40 from a login job) fetches main
  in the live checkout with `--no-write-fetch-head`: it updates `origin/main`, which the value
  call reads, and leaves `FETCH_HEAD` alone (S0's request, after the 26 December travel race).
