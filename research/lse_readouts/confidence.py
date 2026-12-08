"""Grade each event's timing (run after timing.py and the SEC acceptance check).

high: a jump on the book's own day, or within two hours of the SEC's acceptance of a
filing tied to the result. medium: no clear jump, so the book's day is used. low: a jump
at the open (09:30 to 09:35 New York) on a day the book does not name, which may be the
next session's opening gap rather than the news. Everything else: medium.
"""
import json

from lse import STORE

t = json.loads((STORE / "timing.json").read_text())
check = json.loads((STORE / "timing_check.json").read_text()) if (STORE / "timing_check.json").exists() else []
confirmed = {(c["ticker"], c["onset"]) for c in check if abs(c["minutes"]) <= 120}
panel = {str(e["id"]): e for e in json.loads((STORE / "panel.json").read_text())}
for k, v in t.items():
    if v["status"] != "jump":
        v["confidence"] = "medium" if v["status"] == "no clear jump" else "none"
        continue
    at_open = v["onset_ny"][11:16] <= "09:35" and v["onset_ny"][11:16] >= "09:30"
    if v["book_lag_days"] == 0 or (panel[k]["ticker"], v["onset_utc"]) in confirmed:
        v["confidence"] = "high"
    elif at_open:
        v["confidence"] = "low"
    else:
        v["confidence"] = "medium"
(STORE / "timing.json").write_text(json.dumps(t, indent=1, default=str))
from collections import Counter
print(Counter(v["confidence"] for v in t.values()))
