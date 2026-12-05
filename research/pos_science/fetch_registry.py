"""Phase 2's trials from ClinicalTrials.gov's API (v2), page by page, kept compressed.

Industry-sponsored interventional Phase 2, 2/3 and 3 trials with a primary completion from
2008 to 2023: the protocol, the derived MeSH browse, whether results are posted, and the
outcome measures with their statistical analyses. Each page is written to
``pos/ctgov/page_NNNN.json.gz`` with the token that fetched it, so an interrupted run
resumes where it stopped. Public data; nothing here is sent anywhere.
"""

from __future__ import annotations

import gzip
import json
import time
import urllib.parse
import urllib.request

from genetics import STORE

DIR = STORE / "ctgov"
ADV = ("AREA[StudyType]INTERVENTIONAL AND AREA[LeadSponsorClass]INDUSTRY AND "
       "AREA[PrimaryCompletionDate]RANGE[2008-01-01,2023-12-31] AND "
       "(AREA[Phase]PHASE2 OR AREA[Phase]PHASE3)")
FIELDS = "protocolSection,derivedSection,hasResults,resultsSection.outcomeMeasuresModule"
PAGE = 200


def main():
    DIR.mkdir(parents=True, exist_ok=True)
    done = sorted(DIR.glob("page_*.json.gz"))
    token, n = None, 0
    if done:
        last = json.loads(gzip.open(done[-1]).read())
        token, n = last.get("nextPageToken"), len(done)
        if token is None:
            print("complete:", n, "pages")
            return
    while True:
        q = {"filter.advanced": ADV, "pageSize": PAGE, "fields": FIELDS}
        if token:
            q["pageToken"] = token
        url = "https://clinicaltrials.gov/api/v2/studies?" + urllib.parse.urlencode(q)
        for attempt in range(6):
            try:
                body = urllib.request.urlopen(urllib.request.Request(
                    url, headers={"User-Agent": "novatalis-lens-research"}), timeout=120).read()
                break
            except Exception:                                # noqa: BLE001
                time.sleep(2 ** attempt * 2)
        else:
            raise SystemExit(f"page {n} failed after retries")
        d = json.loads(body.decode())
        with gzip.open(DIR / f"page_{n:04d}.json.gz", "wt") as f:
            json.dump({"studies": d.get("studies") or [], "nextPageToken": d.get("nextPageToken")}, f)
        n += 1
        token = d.get("nextPageToken")
        print(n, len(d.get("studies") or []), flush=True)
        if not token:
            break
        time.sleep(0.5)
    print("complete:", n, "pages")


if __name__ == "__main__":
    main()
