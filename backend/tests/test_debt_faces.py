"""Total debt against every filed balance sheet, and the reader of those balance sheets.

The fixture holds each SEC filer's borrowing facts as EDGAR's company facts carried them
on 2026-12-26, and the borrowings lines of every balance sheet it filed from its
September 2025 quarter to its June 2026 one, read from the SEC Financial Statement Data
Sets with the filer's own captions. The ladder has only the tags. The faces are what it
is held to (audit BS-1 of the 2026-12-26 accuracy review: four companies' debt read
$18bn short). Rebuild with ``backend/fsds_faces.py debt-fixture``.
"""

import io
import json
import zipfile
from pathlib import Path

import pytest

import companyfacts
import fsds_faces
from companyfacts import total_debt_series

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "debt_faces.json").read_text())

# A face and the ladder agree where they are the same figure to a tenth of a percent.
# Tighter than any leg this test exists for: Sanofi's note total sits 0.6% off its face.
TOLERANCE = 0.001

# Dates the ladder gives no figure for, each with why. It stands aside there on purpose,
# and the book takes the debt from a row a person read off the filing
# (data/balance_sheet_updates.csv) or from the filer's own statement that it has borrowed
# nothing (data/no_borrowings.csv). A new entry here is a filing somebody has to read.
STANDS_ASIDE = {
    ("ALNY", "2025-09-30"): "before its first current-portion tag, so the gap rule holds",
    ("ALNY", "2026-03-31"): "company facts carry no convertible debt fact for the date",
    ("ARWR", "2025-09-30"): "a drawn facility alone, under tags no basis reads",
    ("ARWR", "2025-12-31"): "a drawn facility alone, under tags no basis reads",
    ("ARWR", "2026-03-31"): "converts beside a drawn facility: no basis sums instruments",
    ("ARWR", "2026-06-30"): "converts beside a drawn facility: no basis sums instruments",
    ("AZN", "2026-06-30"): "company facts carry no 2026 interim balance sheet",
    ("IONS", "2025-09-30"): "its non-current converts are tagged with a dimension alone",
    ("IONS", "2026-03-31"): "its non-current converts are tagged with a dimension alone",
    ("IONS", "2026-06-30"): "its non-current converts are tagged with a dimension alone",
    ("IOVA", "2025-09-30"): "a $1.0mm note payable under a tag no basis reads",
    ("IOVA", "2025-12-31"): "a $1.0mm note payable under a tag no basis reads",
    ("IOVA", "2026-03-31"): "a $1.0mm note payable under a tag no basis reads",
    ("KYTX", "2026-03-31"): "the term loan is tagged as a line of credit that quarter",
    ("LEGN", "2026-03-31"): "company facts carry no 2026 interim balance sheet",
    ("LEGN", "2026-06-30"): "company facts carry no 2026 interim balance sheet",
    ("MRNA", "2025-12-31"): "converts beside a drawn line from 2026-09-30 empty the series",
    ("MRNA", "2026-03-31"): "converts beside a drawn line from 2026-09-30 empty the series",
    ("MRNA", "2026-06-30"): "converts beside a drawn line from 2026-09-30 empty the series",
    ("NVS", "2026-06-30"): "company facts carry no 2026 interim balance sheet",
    ("SNY", "2026-06-30"): "company facts carry no 2026 interim balance sheet",
}

# Dates the ladder gives a figure the face does not, each with why. Two, both known.
DIFFERS = {
    # Ionis tags its whole "Long-term obligations" face line LongTermLoansFromBank,
    # $28.1mm; its debt note carries $8.9mm of that as debt, which is what the ladder
    # reads (LongTermDebtNoncurrent).
    ("IONS", "2025-12-31"): (1_779_355_000, 1_760_140_000),
    # Sarepta tagged LongTermDebt at $140.5mm that quarter, one series of its notes,
    # against $1,035.1mm of long-term debt on its face. Its later quarters tag the whole.
    ("SRPT", "2025-09-30"): (1_035_086_000, 140_521_000),
}


def _same(left, right):
    return abs(left - right) <= max(abs(left), abs(right)) * TOLERANCE


def _reading(ticker, face):
    """(state, ladder value) for one face: equal, aside or differs."""
    series = total_debt_series(FIXTURE["filers"][ticker]["facts"])
    day = fsds_faces.near(face["date"], list(series))
    if day is None:
        return ("equal" if not face["total"] else "aside"), None
    value = series[day]["val"]
    return ("equal" if _same(value, face["total"]) else "differs"), value


def test_every_filed_face_is_read_or_the_ladder_stands_aside():
    """270 balance sheets of 73 filers. The ladder's total is the face's borrowings on
    every one it answers for, bar the two differences named above, and it answers for
    none of the dates named above. On 2026-12-26 it read a different figure on twelve
    (AbbVie's four, AstraZeneca, Biogen, GSK, Novartis, Sanofi, uniQure and the two)."""
    aside, differs, faces = {}, {}, 0
    for ticker, filer in FIXTURE["filers"].items():
        for face in filer["faces"]:
            faces += 1
            state, value = _reading(ticker, face)
            if state == "aside":
                aside[(ticker, face["date"])] = face["total"]
            elif state == "differs":
                differs[(ticker, face["date"])] = (face["total"], value)
    assert len(FIXTURE["filers"]) == 73 and faces == 270
    assert set(aside) == set(STANDS_ASIDE)
    assert set(differs) == set(DIFFERS)
    for key, (face_total, value) in differs.items():
        assert _same(face_total, DIFFERS[key][0]) and _same(value, DIFFERS[key][1])


def _at(ticker, day):
    return total_debt_series(FIXTURE["filers"][ticker]["facts"])[day]


def test_a_non_current_line_takes_its_current_portion_and_the_short_term_borrowings():
    """AbbVie tags its face with the lease-mixed concept, which is the non-current
    amount. Read as the total it stood at $72,230mm at 2026-09-30 against $80,903mm:
    $72,230mm, the $8,673mm current portion and no short-term borrowings that day. At
    2025-12-31 the face is $58,941mm + $6,056mm + $2,499mm of short-term borrowings."""
    assert _at("ABBV", "2026-09-30")["val"] == 80_903_000_000
    assert _at("ABBV", "2025-12-31")["val"] == 67_496_000_000
    assert _at("ABBV", "2025-12-31")["concept"].endswith("short-term borrowings")


def test_the_long_term_tag_takes_a_current_portion_only_where_a_total_confirms_it():
    """Biogen tags its non-current line LongTermDebt and the current portion of its term
    loan SecuredDebtCurrent. Its NotesPayable is the two together, $7,692.0mm at
    2026-09-30, so the $400.0mm is added. Where nothing is due the tag stands alone."""
    assert _at("BIIB", "2026-09-30")["val"] == 7_692_000_000
    assert _at("BIIB", "2026-06-30")["val"] == 8_090_300_000
    assert _at("BIIB", "2025-12-31")["val"] == 6_286_800_000
    # A filer whose long-term tag is already whole has no total above it, so a current
    # tag beside it is never added on its own say-so.
    facts = {"us-gaap": {
        "LongTermDebt": {"units": {"USD": [
            {"end": "2026-09-30", "val": 857e6, "form": "10-Q", "filed": "2026-11-01"}]}},
        "LongTermDebtCurrent": {"units": {"USD": [
            {"end": "2026-09-30", "val": 158e6, "form": "10-Q", "filed": "2026-11-01"}]}},
    }}
    assert total_debt_series(facts)["2026-09-30"]["val"] == 857e6


def test_an_ifrs_filer_is_read_from_its_two_borrowings_lines():
    """GSK tags its net debt as Borrowings: £14,453mm at 2025-12-31, the figure it also
    tags NetDebt, against £3,012mm + £14,708mm of borrowings on its face. AstraZeneca's
    Borrowings holds $1,803mm of lease liabilities its face shows on lines of their own,
    and Sanofi's sits €112mm above its two face lines."""
    assert _at("GSK", "2025-12-31")["val"] == 17_720_000_000
    assert _at("AZN", "2025-12-31")["val"] == 27_819_000_000
    assert _at("SNY", "2025-12-31")["val"] == 18_590_000_000
    assert _at("NVO", "2025-12-31")["val"] == 130_958_000_000      # as it read before


def test_borrowings_that_is_the_filers_net_debt_is_refused():
    def instants(values):
        return {"units": {"GBP": [{"end": end, "val": val, "form": "20-F",
                                   "filed": "2026-03-01"} for end, val in values]}}
    facts = {"ifrs-full": {
        "Borrowings": instants([("2024-12-31", 13_095e6), ("2025-12-31", 14_453e6)]),
        "NetDebt": instants([("2024-12-31", 13_095e6), ("2025-12-31", 14_453e6)])}}
    assert total_debt_series(facts) == {}
    # A filer whose net debt is its own figure keeps its Borrowings.
    facts["ifrs-full"]["NetDebt"] = instants([("2025-12-31", 9_000e6)])
    assert total_debt_series(facts)["2025-12-31"]["val"] == 14_453e6


def test_parts_beside_borrowings_are_added_only_where_the_face_confirms_the_sum():
    """Novartis: Borrowings $28,729mm is its long-term debt with the current portion,
    and $4,045mm of commercial paper and $682mm of other short-term debt stand beside
    it. Its face lines, less the derivatives in the current one, come to the same
    $33,456mm."""
    assert _at("NVS", "2025-12-31")["val"] == 33_456_000_000
    assert _at("NVS", "2024-12-31")["val"] == 29_455_000_000

    def instant(value):
        return {"units": {"USD": [{"end": "2025-12-31", "val": value, "form": "20-F",
                                   "filed": "2026-02-01"}]}}
    # Without face lines that agree, Borrowings is taken as the filer's total: another
    # filer's short-term borrowings are inside it.
    facts = {"ifrs-full": {"Borrowings": instant(30_000e6),
                           "ShorttermBorrowings": instant(4_000e6),
                           "OtherNoncurrentFinancialLiabilities": instant(26_000e6),
                           "OtherCurrentFinancialLiabilities": instant(5_000e6)}}
    assert total_debt_series(facts)["2025-12-31"]["val"] == 30_000e6


def test_a_current_portion_last_tagged_long_ago_is_not_a_gap():
    """Regeneron tagged $1,500mm of short-term borrowings at 2020-06-30 and none since.
    Every later date read as a gap, so its $1,987mm of notes never resolved and a person
    read each quarter's filing. uniQure's year ends fell to the single long-term tag:
    $71.9mm of payments due against $49.7mm of debt on the face."""
    assert _at("REGN", "2026-09-30")["val"] == 1_987_000_000
    assert _at("QURE", "2025-12-31")["val"] == 49_699_000
    assert _at("QURE", "2026-09-30")["concept"].startswith("LongTermDebtNoncurrent")


def test_a_current_portion_tagged_within_five_quarters_is_still_a_gap():
    def at(end, value):
        return {"end": end, "val": value, "form": "10-Q", "filed": "2026-11-01"}
    long_term = [at("2025-12-31", 40e9), at("2026-09-30", 39e9), at("2027-06-30", 38e9)]
    facts = {"us-gaap": {
        "LongTermDebtNoncurrent": {"units": {"USD": long_term}},
        "DebtCurrent": {"units": {"USD": [at("2025-12-31", 2e9)]}}}}
    series = total_debt_series(facts)
    assert series["2025-12-31"]["val"] == 42e9
    assert "2026-09-30" not in series            # nine months on: a gap in the tagging
    assert series["2027-06-30"]["val"] == 38e9   # eighteen months on: the line has gone
    # One last tagged at nil has gone already.
    facts["us-gaap"]["DebtCurrent"]["units"]["USD"] = [at("2025-12-31", 0)]
    assert total_debt_series(facts)["2026-09-30"]["val"] == 39e9
    # A date before the first tag stays a gap: nothing says the line was not there.
    facts["us-gaap"]["DebtCurrent"]["units"]["USD"] = [at("2027-06-30", 1e9)]
    series = total_debt_series(facts)
    assert "2025-12-31" not in series and series["2027-06-30"]["val"] == 39e9


# --- the reader of the faces --------------------------------------------------------------
def _line(tag, label, value=1.0, members=()):
    return {"tag": tag, "label": label, "value": value, "members": list(members)}


@pytest.mark.parametrize("tag, label, expected", [
    ("LongTermDebtNoncurrent", "Long-term debt", True),
    ("ShortTermBorrowings", "Loans and notes payable", True),
    ("LongTermDebtAndCapitalLeaseObligations",
     "Long-term debt and finance lease obligations", True),
    ("ConvertibleDebtNoncurrent", "Convertible senior notes, net", True),
    ("CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings",
     "Collaboration interest-bearing advanced funding", True),
    ("OtherNoncurrentFinancialLiabilities", "Financial debts", True),
    ("NonCurrentLeaseLiabilitiesLoansAndBorrowings",
     "Lease liabilities, loans and borrowings", False),
    ("OperatingLeaseLiabilityNoncurrent", "Long-term lease liabilities", False),
    ("AvailableForSaleSecuritiesDebtSecuritiesCurrent", "Marketable debt securities", False),
    ("PreferredStockValue", "Class A convertible preferred stock", False),
    ("AccountsPayableCurrent", "Accounts payable", False),
    ("LiabilitiesCurrent", "Total current liabilities", False),
    ("EscrowDeposit", "Escrow deposit for maturity of convertible senior notes", False),
])
def test_which_face_lines_are_borrowings(tag, label, expected):
    assert fsds_faces.is_borrowing(_line(tag, label)) is expected


def test_a_line_tagged_by_dimension_alone_is_its_members_added_up():
    """Ionis's "Convertible senior notes, net" has no fact without a dimension: one
    member a series, $569.3mm due 2028 and $753.4mm due 2030 at 2026-06-30."""
    line = _line("ConvertibleDebtNoncurrent", "Convertible senior notes, net", None, [
        {"segments": "DebtInstrument=ConvertibleSeniorNotesDue2028;", "value": 569.3e6},
        {"segments": "DebtInstrument=ConvertibleSeniorNotesDue2030;", "value": 753.4e6}])
    assert fsds_faces.amount(line) == pytest.approx(1_322.7e6)
    # Members along two axes are not one line split up, and are not added.
    line["members"].append({"segments": "Maturity=LaterThanOneYear;", "value": 1.0})
    assert fsds_faces.amount(line) is None


def test_a_line_shared_with_derivatives_is_read_from_its_debt_member():
    face = {"lines": [
        _line("OtherNoncurrentFinancialLiabilities", "Financial debts", 27_935e6),
        _line("OtherCurrentFinancialLiabilities",
              "Financial debts and derivative financial instruments", 5_602e6, [
                  {"segments": "GroupsOfFinancialAssetsLiabilities=FinancialDebt;",
                   "value": 5_521e6},
                  {"segments": "GroupsOfFinancialAssetsLiabilities="
                               "DerivativeFinancialInstruments;", "value": 81e6}]),
        _line("CurrentLeaseLiabilities", "Lease liabilities", 263e6)]}
    got = fsds_faces.borrowings(face)
    assert got["total"] == 33_456e6 and got["mixed"] == []
    # With no member to read, the whole line is taken and named as an upper bound.
    face["lines"][1]["members"] = []
    got = fsds_faces.borrowings(face)
    assert got["total"] == 33_537e6
    assert got["mixed"] == ["OtherCurrentFinancialLiabilities"]


def test_a_face_date_finds_a_52_week_filers_day():
    assert fsds_faces.near("2026-06-30", ["2026-03-29", "2026-06-28"]) == "2026-06-28"
    assert fsds_faces.near("2026-06-30", ["2026-03-31"]) is None


def _archive(tmp_path):
    """A data set with one 10-Q: a balance sheet of four lines, one parenthetical, and a
    second statement the reader must leave alone."""
    def table(header, rows):
        return "\n".join("\t".join(r) for r in [header] + rows) + "\n"
    sub = table(["adsh", "cik", "name", "form", "period", "fy", "fp", "filed"], [
        ["0001-26-000001", "111", "FILER", "10-Q", "20260630", "2026", "Q2", "20260730"],
        ["0002-26-000001", "222", "OTHER", "10-Q", "20260630", "2026", "Q2", "20260730"]])
    pre = table(["adsh", "report", "line", "stmt", "inpth", "rfile", "tag", "version",
                 "plabel", "negating"], [
        ["0001-26-000001", "2", "1", "BS", "0", "H", "CashAndCashEquivalentsAtCarryingValue",
         "us-gaap/2025", "Cash and cash equivalents", "0"],
        ["0001-26-000001", "2", "2", "BS", "0", "H", "LongTermDebtCurrent", "us-gaap/2025",
         "Current portion of long-term debt", "0"],
        ["0001-26-000001", "2", "3", "BS", "0", "H", "ConvertibleDebtNoncurrent",
         "us-gaap/2025", "Convertible senior notes, net", "0"],
        ["0001-26-000001", "2", "4", "BS", "0", "H", "Liabilities", "us-gaap/2025",
         "Total liabilities", "0"],
        ["0001-26-000001", "3", "1", "BS", "1", "H", "CommonStockParOrStatedValuePerShare",
         "us-gaap/2025", "Common stock, par value", "0"],
        ["0001-26-000001", "4", "1", "IS", "0", "H", "Revenues", "us-gaap/2025",
         "Revenue", "0"],
        ["0002-26-000001", "2", "1", "BS", "0", "H", "LongTermDebtNoncurrent",
         "us-gaap/2025", "Long-term debt", "0"]])
    num = table(["adsh", "tag", "version", "ddate", "qtrs", "uom", "segments", "coreg",
                 "value", "footnote"], [
        ["0001-26-000001", "CashAndCashEquivalentsAtCarryingValue", "us-gaap/2025",
         "20260630", "0", "USD", "", "", "500000000.0000", ""],
        ["0001-26-000001", "LongTermDebtCurrent", "us-gaap/2025", "20260630", "0", "USD",
         "", "", "25000000.0000", ""],
        ["0001-26-000001", "LongTermDebtCurrent", "us-gaap/2025", "20251231", "0", "USD",
         "", "", "99000000.0000", ""],                       # the comparative column
        ["0001-26-000001", "ConvertibleDebtNoncurrent", "us-gaap/2025", "20260630", "0",
         "USD", "DebtInstrument=NotesDue2028;", "", "300000000.0000", ""],
        ["0001-26-000001", "ConvertibleDebtNoncurrent", "us-gaap/2025", "20260630", "0",
         "USD", "DebtInstrument=NotesDue2030;", "", "450000000.0000", ""],
        ["0001-26-000001", "Liabilities", "us-gaap/2025", "20260630", "0", "USD", "", "",
         "900000000.0000", ""],
        ["0002-26-000001", "LongTermDebtNoncurrent", "us-gaap/2025", "20260630", "0",
         "USD", "", "", "7000000.0000", ""]])
    path = tmp_path / "fsds_2026q3.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("sub.txt", sub)
        archive.writestr("pre.txt", pre)
        archive.writestr("num.txt", num)
    return tmp_path


def test_a_face_is_read_from_the_data_sets_in_the_filers_order(tmp_path):
    found = fsds_faces.faces(["0000000111"], _archive(tmp_path))
    assert list(found) == ["111"]                    # the other filer was not asked for
    (face,) = found["111"]
    assert (face["form"], face["period"], face["adsh"]) == (
        "10-Q", "2026-06-30", "0001-26-000001")
    assert [l["label"] for l in face["lines"]] == [
        "Cash and cash equivalents", "Current portion of long-term debt",
        "Convertible senior notes, net", "Total liabilities"]
    current, converts = face["lines"][1], face["lines"][2]
    assert current["value"] == 25e6                  # this balance sheet, not the last
    assert converts["value"] is None and len(converts["members"]) == 2
    got = fsds_faces.borrowings(face)
    assert got["total"] == 775e6
    assert [l["tag"] for l in got["lines"]] == ["LongTermDebtCurrent",
                                                "ConvertibleDebtNoncurrent"]


def test_the_fixture_keeps_each_concepts_last_tag_before_its_window():
    """The ladder asks when a current portion was last tagged, so the cut keeps one
    instant before the window for every concept."""
    def at(end, value):
        return {"end": end, "val": value, "form": "10-K", "filed": end}
    payload = {"facts": {"us-gaap": {
        "ShortTermBorrowings": {"units": {"USD": [at("2019-12-31", 0), at("2020-06-30", 1.5e9)]}},
        "LongTermDebtNoncurrent": {"units": {"USD": [at("2023-12-31", 1.98e9),
                                                      at("2025-12-31", 1.99e9)]}},
        "Revenues": {"units": {"USD": [at("2025-12-31", 9e9)]}},
        "AvailableForSaleSecuritiesDebtSecuritiesCurrent": {
            "units": {"USD": [at("2025-12-31", 5e9)]}}}}}
    facts = fsds_faces.fixture_facts(payload)
    cut = facts["us-gaap"]
    assert set(cut) == {"ShortTermBorrowings", "LongTermDebtNoncurrent"}
    assert [e["end"] for e in cut["ShortTermBorrowings"]["units"]["USD"]] == ["2020-06-30"]
    assert [e["end"] for e in cut["LongTermDebtNoncurrent"]["units"]["USD"]] == [
        "2023-12-31", "2025-12-31"]
    assert companyfacts.total_debt_series(facts)["2025-12-31"]["val"] == 1.99e9
