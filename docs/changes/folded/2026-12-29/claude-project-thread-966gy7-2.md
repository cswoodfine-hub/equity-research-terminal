# claude/project-thread-966gy7: Key insights reads in full with the sidebar open

Label: facts (display only; no company's value moves; only `frontend/components/companypage/` changes)

- With the sidebar open at 1,440 pixels wide, Key insights is about 1,130 wide and its text is at its smallest size, 11px, while its columns had fixed widths. The integrator found the drugs' names in "Readouts and decisions" cut to a letter or two in the live terminal on 2026-12-29, after #135. Four more cut-offs were on the same page: the end of each "Protected to" and "Next readout" date in Key assets ("Apr 203"), the share move on the right-hand news stories, the button on the peers panel for the two biotech groups, and the 12-month range running into the reliability tier.
- Panels now close up by their own width and not the window's (container queries in `style.css`).
  - Readouts: the bar between the two outcomes goes, and "to" and "or" with it; the heads read "If it fails" and "If it works". The size, the odds and all four figures stay. The name gets 7.6rem at 1,130, what it has at 1,440 with the sidebar closed, and 5.3rem at 1,060.
  - Key assets: the bar's column goes, and the name takes the room.
- The line over the readouts says "usual share move", since the short heads no longer say whose move it is.
- Checked on all 76 companies at 1130x790, 1200x700, 1440x790 and 1920x1080, with the saved figures of 28 December: nothing runs past its panel and no page scrolls. At 1,440 and wider only that line's wording changes.
