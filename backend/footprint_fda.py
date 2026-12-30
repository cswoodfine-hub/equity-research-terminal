"""FDA's own files on drug plants, set against the plants on file.

FDA's site turns programs away, so the files are saved from a browser into one folder:

    InspectionsDataset.xlsx, CitationsDataset.xlsx   "Entire data set" on
        https://datadashboard.fda.gov/oii/cd/inspections.htm
    ComplianceDataset.xlsx                           the same on
        https://datadashboard.fda.gov/oii/cd/complianceactions.htm
    drls_reg.zip                                     the register of drug plants, on
        https://www.fda.gov/drugs/drug-approvals-and-databases/drug-establishments-current-registration-site

    python backend/footprint_fda.py FOLDER            what is new for the plants on file
    python backend/footprint_fda.py FOLDER --write    and add the new inspections to the register

An inspection is a line of FDA's file, so it is added as FDA gives it. A warning letter, and a
plant whose registration has run out, are only listed: somebody has to read what each means.

The register of plants holds names and emails. No column of it is read but the plant's number and
the day its registration runs to, and the file is never committed.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import pathlib
import re
import sys
import zipfile

import footprint

INSPECTIONS, CITATIONS = "InspectionsDataset.xlsx", "CitationsDataset.xlsx"
ACTIONS, REGISTER = "ComplianceDataset.xlsx", "drls_reg.zip"
SOURCE = "fda-inspections"
RESULT = {"No Action Indicated (NAI)": "NAI", "Voluntary Action Indicated (VAI)": "VAI",
          "Official Action Indicated (OAI)": "OAI"}
# Which list of citations goes with an inspection's subject. The rest are Biologics.
PROGRAM = {"Drug Quality Assurance": "Drugs", "Compliance: Devices": "Devices"}
CHECK = "fda-inspections"       # its row in upkeep.csv holds the day the files were last read
POSTED = 90                     # days FDA can take to put a letter in its data set
FIELDS = ("inspection_id", "fei", "ended", "result", "area", "citations", "source_id")
LETTER = "Warning Letter"


def table(path: pathlib.Path):
    """The rows of a workbook's first sheet, by the names in its first line."""
    import openpyxl
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        lines = book.worksheets[0].iter_rows(values_only=True)
        head = [str(h or "").strip() for h in next(lines)]
        for line in lines:
            yield dict(zip(head, line))
    finally:
        book.close()


def _day(value) -> str:
    """A date however the workbook holds it: as a date, as Excel's count of days, or as text."""
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    text = str(value or "").strip()
    if re.fullmatch(r"\d+(\.0)?", text):
        return (dt.date(1899, 12, 30) + dt.timedelta(days=int(float(text)))).isoformat()
    for shape in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(text, shape).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"not a date: {value!r}")


def _number(value) -> str:
    return re.sub(r"\.0$", "", str(value or "").strip())


def on_file(book: dict) -> dict:
    """{FDA's number: the plant's name} for every plant on file."""
    return {n: s["name"] for s in book["sites"] for n in footprint.numbers(s)}


def inspections(folder: pathlib.Path, feis: set) -> dict:
    """{inspection_id: row} for the inspections of these plants that looked at making medicines."""
    out: dict = {}
    for r in table(folder / INSPECTIONS):
        fei, area = _number(r["FEI Number"]), r["Project Area"]
        if fei in feis and area in footprint.MAKING_AREAS and r["Classification"] in RESULT:
            subject = re.sub(r"[^a-z0-9]+", "-", area.lower()).strip("-")
            key = f"{_number(r['Inspection ID'])}-{subject}"
            out[key] = {"inspection_id": key, "fei": fei, "ended": _day(r["Inspection End Date"]),
                        "result": RESULT[r["Classification"]], "area": area, "citations": "",
                        "source_id": SOURCE}
    wanted = {key.partition("-")[0] for key in out}
    cited: dict = {}
    for r in table(folder / CITATIONS):
        if _number(r["Inspection ID"]) in wanted:
            words = f"{r['Act/CFR Number'] or ''} {r['Short Description'] or ''}".strip()
            cited.setdefault((_number(r["Inspection ID"]), r["Program Area"]), {})[words] = None
    for key, row in out.items():
        found = cited.get((key.partition("-")[0], PROGRAM.get(row["area"], "Biologics")), {})
        row["citations"] = " | ".join(found)
    return out


def letters(folder: pathlib.Path, feis: set, after: str) -> list:
    """(day, FDA's number) of each warning letter to one of these plants since a day."""
    return sorted({(_day(r["Action Taken Date"]), _number(r["FEI Number"]))
                   for r in table(folder / ACTIONS)
                   if _number(r["FEI Number"]) in feis and r["Action Type"] == LETTER
                   and _day(r["Action Taken Date"]) > after})


def registered(folder: pathlib.Path) -> dict:
    """{FDA's number: the day its registration runs to}. Those two columns are all it reads."""
    out: dict = {}
    with zipfile.ZipFile(folder / REGISTER) as held, held.open("drls_reg.txt") as raw:
        lines = csv.reader(io.TextIOWrapper(raw, encoding="latin-1"), delimiter="\t",
                           quoting=csv.QUOTE_NONE)
        head = [h.strip() for h in next(lines)]
        number, until = head.index("FEI_NUMBER"), head.index("EXPIRATION_DATE")
        for line in lines:
            if len(line) > until and line[number].strip():
                fei = line[number].strip().lstrip("0")
                out[fei] = max(out.get(fei, ""), _day(line[until]))
    return out


def news(folder: pathlib.Path, book: dict, today: dt.date | None = None) -> dict:
    """What the files in a folder say about the plants on file that the registers do not."""
    today = (today or dt.date.today()).isoformat()
    names = on_file(book)
    held = {r["inspection_id"]: r for r in book["inspections"]}
    out: dict = {"names": names, "new": [], "changed": [], "letters": [], "gone": []}
    if (folder / INSPECTIONS).exists():
        for key, row in inspections(folder, set(names)).items():
            was = held.get(key)
            if was is None:
                out["new"].append(row)
            elif any(was[f] != row[f] for f in ("result", "ended", "citations")):
                out["changed"].append((was, row))
    if (folder / ACTIONS).exists():
        done = next((r["done"] for r in book["upkeep"] if r["check_id"] == CHECK), "")
        after = footprint.day(done) - dt.timedelta(days=POSTED) if done else ""
        out["letters"] = letters(folder, set(names), str(after))
    if (folder / REGISTER).exists():
        listed = registered(folder)
        # A plant that makes a medicine sold in the US has to be registered. A laboratory, or a
        # plant that serves other markets, does not.
        ships = {r["site_id"] for r in book["links"] if r["stage"] == "commercial"
                 and r["step"] in footprint.MAKING and r["market"] in ("US", "World")
                 and not r["until"]}
        for site in book["sites"]:
            until = [listed.get(n.lstrip("0"), "") for n in footprint.numbers(site)]
            if site["site_id"] in ships and until and max(until) < today:
                out["gone"].append(footprint.numbers(site)[0])
    return out


def write(rows: list, root: pathlib.Path) -> None:
    """Add inspections to the register, each in place of the one it corrects."""
    path = root / "inspections.csv"
    with open(path, newline="", encoding="utf-8") as handle:
        held = {r["inspection_id"]: r for r in csv.DictReader(handle)}
    held.update({r["inspection_id"]: r for r in rows})
    with open(path, "w", newline="", encoding="utf-8") as handle:
        out = csv.DictWriter(handle, FIELDS, lineterminator="\n")
        out.writeheader()
        out.writerows(held.values())


def main(argv: list) -> int:
    paths = [a for a in argv[1:] if not a.startswith("--")]
    if len(paths) != 1:
        print(__doc__)
        return 2
    book = footprint.load()
    got = news(pathlib.Path(paths[0]), book)
    names = got["names"]
    for row in sorted(got["new"], key=lambda r: r["ended"], reverse=True):
        print(f"new: {names[row['fei']]}, {row['ended']}, "
              f"{footprint.RESULTS[row['result']].lower()} ({row['area']})")
    for was, row in got["changed"]:
        print(f"changed: {names[row['fei']]}, {was['ended']} {was['result']} is now "
              f"{row['ended']} {row['result']}")
    for day, fei in got["letters"]:
        print(f"warning letter to read: {names[fei]}, {day}")
    for fei in got["gone"]:
        print(f"not registered with FDA today: {names[fei]} ({fei})")
    print(f"{len(got['new'])} new inspections, {len(got['changed'])} changed, "
          f"{len(got['letters'])} letters and {len(got['gone'])} plants to look into")
    if "--write" in argv:
        write(got["new"] + [row for _, row in got["changed"]], footprint.REGISTERS)
        print("inspections written")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
