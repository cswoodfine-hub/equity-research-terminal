# Footprint registers

Where each company's medicines are made, tested, sold and delivered, who can give them, and why each row
is believed. The Footprint tab reads these files through `backend/footprint.py`. Nothing here reaches a
forecast or a value.

They sit outside `data/` on purpose. The response cache stamps every valuation against the newest
file under `data/`, so a corrected address there would make the terminal value 76 companies again.

## The files

| File | One row is |
|---|---|
| `sites.csv` | A place, once, whoever uses it |
| `roles.csv` | A company at a place, and how: `owned`, `leased`, `contract` or `partner` (rule 11) |
| `links.csv` | A product, a manufacturing step and a place |
| `inspections.csv` | An FDA inspection of a plant, by its FDA number (`fei`) |
| `events.csv` | A warning letter, a rejection, a decision ahead or a change (rule 12) |
| `projects.csv` | Capacity announced, being built, opened, closing, being sold, closed or dropped (rule 16). `shared_with` names the other projects one printed amount covers |
| `countries.csv` | A fact known only to the country. It never becomes a point on the map |
| `tariffs.csv`, `agreements.csv` | The US tariff rule for a country or a company |
| `counts.csv` | Staff and site counts as the company states them |
| `by_country.csv` | Sales or staff in one country or region, with the total they are part of (see below) |
| `labels.csv` | How a medicine is kept and taken, as its US label says (rule 17) |
| `channels.csv` | Who a company sells through, as its own report says |
| `therapies.csv` | A cell, gene or radioactive medicine: what it is, what it is made from, and its days from cells taken to dose |
| `therapy_steps.csv` | One step of such a medicine's way to a patient, in our words (rule 13) |
| `centre_lists.csv` | A list of the centres that can give a therapy: whose it is, and whether it is whole (rule 18) |
| `centres.csv` | A hospital or clinic, once, whichever lists name it |
| `centre_rows.csv` | A centre on a list, and what it does there |
| `centre_stays.csv` | Medicare's CAR-T stays at a centre in one year |
| `programmes.csv` | A hospital programme accredited for cell therapy by FACT, for a medicine with no list |
| `rules.csv` | A country's rule that a reader needs beside the facts, such as the BIOSECURE Act |
| `trial_places.csv` | A town where a trial has a site, once, under a number that never changes |
| `trial_sites.csv` | A trial on the day it was read: how many sites, how many open, and in which towns |
| `town_points.csv` | A town the trial registry puts in the wrong place, and where it is |
| `town_names.csv` | A spelling the registry gives no point for, such as Shinjuku-ku, and the town it is in |
| `coverage.csv` | A company that has been researched, and when |
| `upkeep.csv` | An outside register or list the terminal does not read for itself: how often to read it again, the day it last was, and how |
| `gaps.csv` | What is not known, in plain words |
| `sources.csv` | A document or data set |
| `evidence.csv` | Why a row is believed: the source, the words, and how it was checked |

## Rules

1. **Every row has evidence.** So does every size, staff count, capacity, hazard, opening date and
   "only plant", each on a row of its own with that field named in `fields`. `part` on a link is for
   what settles which of a medicine's ingredients the plant makes. It is listed and never counts in the
   rating.
2. **`sole` needs the source's own words.** "The only plant on file" is not "the only plant".
   `only` means no other plant anywhere, `own_only` the company's only plant of its own, and
   `one_of_two` one of two. "We rely entirely on" one firm, or an entire supply made with no approved
   back-up, says it too, and "dual sourcing" says two.
   `one_of_many` is the exception and needs no quote: ten or more plants on file each make the
   same dose for the patients nearby, as a pharmacy does for a scan. No one of them holds up its
   sales, so the page lights each and counts the sales at none.
3. **A place appears once.** If two companies use it, it has two rows in `roles.csv`. If FDA holds it
   under two numbers, `fei` lists both with a semicolon between them. A medicine two covered companies
   both sell has a row in `links.csv` for each, under its own `asset_id`, and a company's page shows its own.
4. **A fact known only to the country goes in `countries.csv`.** `precision` says whether a point is
   the address, the postcode or the town.
5. **`stage` says whether the product is made there now.** Only `commercial` counts towards the
   sales resting on a plant. `planned` is lined up and not begun, `clinical` is trial supply, `ended` is
   past, and `unstated` is a plant named with no use. `authorised` is a US trade zone permission, which
   does not show use. A site that only signs off batches for sale (`release`) is not a maker.
   A site's own note never says that no source names its medicines where a link names one.
6. **`market` is whose record names the plant**, not where its output goes: `US` for a US label or filing, `EU`
   for the EU register, `Asia` for a licence in Taiwan or Singapore, `NZ` for New Zealand's register, `China`
   where the source says it is made for China, `World` where the company says it serves every market. Only `US`
   and `World` count as a US source.
   Taiwan's register lists a licence's makers without pairing them with steps, so where it names several and
   nothing else settles which does what, the evidence row's basis is `judgement`. New Zealand's gives the maker
   of each step. Only an approval that stands there makes a link. A lapsed one settles which plant of a firm is
   meant and nothing more.
7. **`origin` is who knows the thing, not who printed it.** A trade paper quoting a release speaks for
   the company. Two rows with one origin are one source.
8. **Quotes are short.** A web page is quoted once, in under 15 words. Filings, labels and FDA letters
   may carry one sentence.
9. **No people.** FDA's registration file and some clinic lists hold names, emails and phone numbers.
   None is copied here, and the check refuses them in a centre's row.
10. **Nothing licensed.** The repository is public.
11. **`owned` means the company runs the site itself.** It says nothing on who holds the freehold.
   `leased` is used only where a source says so. The page says "own plant" and "Runs it".
12. **A letter on file is about a plant.** FDA also writes to head offices about advertising, and those
   letters are left out. Warning letters go back three years. A letter to an outside manufacturer has a
   blank `ticker`. A rejection is tied to a plant only where the company, FDA or the press names it.
13. **A step's `headline` and `text` each read on their own**, because the page shows either without the
   other. Give the text in our words, name nobody as the only one unless the source does, and list in
   `named` who the step's source names (`;` between them).
14. **One medicine has one name on a company's rows, and one name is one medicine.** The page joins its
   plants, events and countries by that name.
15. **A company's first gap stands under the opening sentence** where no plant is known to make what
   it sells or hopes to sell. Put the one that matters most first.
16. **What a company plans to close or sell is a project too.** Its status is `closing` or `selling`
   until it happens, then `closed` or `sold`, and `due_text` says by when. The place itself is
   `closing` only where all of it goes. One being sold stays `operating` until it changes hands, and
   so does one that only loses a line. A project belongs to the company in its `ticker`. Where others
   use the plant, their pages draw it grey with the owner's name and list it apart, so a project two
   companies share needs one row, and its `purpose` says who shares it.
17. **A label belongs to a company's own product.** `labels.csv` is keyed by company and asset, so a
   partner's asset for the same medicine needs its own row, and so does a group such as "Invega
   Sustenna family". Read the label of the form that is sold: Ozempic's tablets and injection, and
   Merck's two Emend products, each have their own, kept in different ways. `kept` is the label's
   storage in a few words, `keep` one of `fridge`, `room`, `frozen` or `cool`, and `taken` how the
   patient gets it. `dated` is the label's effective date. In the rows read on 30 December 2026 it is
   the day DailyMed last updated the page.
18. **A centre is a fact from a list, never a plant.** Clinics stay out of `sites.csv`. `whole` is `yes`
   only where the maker's own list was read to its end. A part of a list is a floor, is rated by its
   weakest source, and `stated` keeps the maker's own count beside it. `kind` says what the centre does:
   `gives`, `trained`, `named` or `network` can give the therapy, while `training`, `collects` and
   `surgery` can't yet or don't. The rating is for the names, not for the count the maker states.
19. **FDA's product list names the firm that makes a drug, not the plant and not the buyer.** The entry
   (`fda-ndc`) is the maker's own and FDA does not vouch for it, so the maker is its `origin`. Where the
   firm has one plant in FDA's register, that plant has the link. Where it has several and nothing else
   settles which, each has one, `unstated` and a `judgement`. A source that names the firm and not the
   medicine backs the role and not the link. Makers of generics are on the list too, and some give the
   brand's approval day as the start of their own entry. So an entry counts only where the firm is the
   company itself, its partner or a contract maker. Where copies are on sale in the US, a contract
   maker's entry also needs a tie to the brand: a start on the approval day or before the first copy,
   the plant's former owner, or a source that names the firm for it.
20. **A plant that makes one of a medicine's active ingredients is no second source for another.** Where a
   medicine has several and one plant is not known to make them all, every ingredient row's note begins with
   what that plant makes, in words the page reads: "Emtricitabine, one of its three ingredients.", "Both of
   its ingredients." or "The US label does not say which of its two ingredients." A label or register that
   names the plant alone can be settled by the record of a medicine that holds one of them by itself, or by
   what FDA's product list has the firm selling. That is a `judgement`, on an evidence row for `part`.
   An antibody sold with an enzyme that lets it go under the skin is left as one ingredient, and the
   enzyme's maker is `unstated`.

## Sales and staff by place

`by_country.csv` splits a company's sales and staff no further than the company does.

- **A total has `area` `*`**, and each of its parts names it in `of`. `what` is `sales`, `staff`, or
  `staff_tax` for a tax report's own count of people, which is never mixed with the annual report's.
- **A country's row has its code in `area`.** A region's has none, and `covers` lists the countries it
  is drawn on: codes, or the regions in `backend/footprint_places.py`. `rest` is every country no
  other part is for, and `none` is a figure no map can draw, such as royalties.
- **`stated` holds the company's own words** where it rounds ("About 27,000") or gives only a share.
- **A row with no `value` is a country the company leaves blank**, and its note says why. Countries
  with the same note are printed together ("Bulgaria, Slovakia and Slovenia: not reported. Listed in
  the report with the staff left blank."), so write one that reads right for one country or several.
- **Begin a region's note "Germany and Switzerland are counted apart."** where others hold some of its
  countries. The opening sentence reads those words, and says "Europe outside Germany and Switzerland".
- No country may be in two parts of one total, and the parts may not pass it.

## Trial sites

`backend/footprint_registry.py` makes `trial_places.csv` and `trial_sites.csv` from saved pulls of
ClinicalTrials.gov, each a folder with `trials_read.csv` and its sites in `trial_sites*.csv`:

```bash
backend/.venv/bin/python backend/footprint_registry.py FOLDER...   # adds what has changed
```

- **They count sites and never patients.** The registry does not say how many each site enrols, and
  a site may enrol none.
- A trial is written again only when its list has changed, so an earlier date still reads the list as
  it stood. A site the sponsor has withdrawn is left out.
- `at` is the trial's towns by their number, with `x3` for three sites there.
- `open` and `waiting` are listed only while a trial recruits. A blank is unknown, not nought.
- **The registry puts some towns in the wrong place**: Milan in Umbria, Munich in Brandenburg. The
  sites' own postcodes showed most of them. `town_points.csv` holds each wrong point and the right
  one, from GeoNames, and a new pull is put right by it. No country count changed.
- **Some towns come with no point.** They take the one the registry gives that town elsewhere.
  `town_names.csv` holds the spellings only a pull of every trial can place, so that a pull of a few
  trials places them alike. A pull adds the new ones; read them, since many cities share a ward's
  name (Chuo-ku, Buk-gu).
- **It also moves towns without notice.** On 29 December 2026 Gurgaon had gone from one wrong place to
  another. So a new point for a town whose name is on file once is taken to be that town. With each
  point left out in turn, the name and the new point disagreed on 3,552 sites, and the name was right
  for 3,381 of them. A row in `town_points.csv` speaks before a name does, so put one there where the
  name is wrong.
- A trial the book follows and the registry was not asked about is counted as unread on the page.
- **The daily refresh reads the trials whose records have changed** (`fetchers/trial_sites_ctgov.py`)
  into the book and never into these files. The page shows the later of the two. Load a full pull
  here when the book's share has grown large; nothing else has to be done to the book.

## Ratings

| Rating | Rule |
|---|---|
| A | A regulator or filing from the last 18 months, and a second source with its own knowledge |
| B | One regulator or filing from the last two years, or a company source that another confirms |
| C | The company alone, or nothing newer than two years |
| D | Trade press only |

A page kept up to date (`standing` is `living`) counts from the day it was read. A dated document
counts from its own date.

## Adding or changing a row

Edit the CSV files, then run the checks from the repository's root:

```bash
backend/.venv/bin/python backend/footprint_check.py              # one line a fault
backend/.venv/bin/python backend/footprint_check.py quotes       # quotes against the filings held
backend/.venv/bin/python backend/footprint_check.py show BMRN    # what the tab will say
```

The check refuses a point outside its country, a plant listed twice, a row with no evidence, an
unknown product or company, one medicine under two names or two under one, a word where the page reads a
number, a country counted twice in one total, a site note its own links contradict, and an "only plant"
with no words behind it. A row that stops being true gets an `until` date rather than being deleted, so an
earlier date still reads as it did.

## Keeping the rows current

Two scripts say what the rows have not caught up with. Neither asks a source.

```bash
backend/.venv/bin/python backend/footprint_upkeep.py             # what is due, for every company
backend/.venv/bin/python backend/footprint_upkeep.py UTHR NVO    # what to read for these
backend/.venv/bin/python backend/footprint_fda.py FOLDER         # FDA's saved files against the plants
```

- **A company is due** when a 10-Q, 10-K or 20-F is newer than the day it was read, or 120 days after
  that day. The list gives the sentences on plants, sites and staff that none of its filings said in
  the 400 days before, its headlines on a site, and what these files expected to have happened by now.
- **Read the filing, not only the headline.** That FDA must first pass the Tainan plant behind
  ralinepag was in a 10-Q and in nothing else.
- **Write what changed, then move `researched_on`** in `coverage.csv` to the day you read it. A line
  that needs no row still has to be read, and moving the day is what clears it.
- **An outside register is due** by its own row in `upkeep.csv`. Put the day in `done` once it is read.
- **Clinic lists and labels are read each quarter**, by the addresses in `sources.csv`. A centre that
  has left its list gets an `until`, a new one a `from`. A list whose site refuses, wants a sign-in or
  shows a bot check is left alone, and the page says it has none. A medicine with sales and no row in
  `labels.csv` reads "Storage not on file": look first for a partner's asset or a name in two forms.
- FDA's site turns programs away, so its files are saved by hand from a browser. `--write` adds the new
  inspections. A warning letter, and a plant that has left FDA's register, are listed for reading. The
  register holds names and emails: never commit it.
- Company, site and trial names go into these files. The people named in a filing never do.

The company's page lists the same lines as "newer items". The API's `/book/data` counts the
companies whose records are current. No page draws that count, so run the first script to see it.

## Credits

Town and postcode points are from [GeoNames](https://www.geonames.org), under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). US street addresses were placed with the
US Census Bureau's geocoder. The Footprint tab prints both.

Makers named for Taiwan are from the Taiwan Food and Drug Administration's
[list of medicine licences](https://data.gov.tw/en/datasets/9123), dataset 9123, as read on 29 December
2026, under the [Open Government Data License, version 1.0](https://data.gov.tw/en/license).

Contains information from the
[listing of registered therapeutic products](https://data.gov.sg/datasets/d_767279312753558cbf19d48344577084/view)
accessed on 29 December 2026 from the Health Sciences Authority through data.gov.sg, which is made
available under the terms of the
[Singapore Open Data Licence version 1.0](https://data.gov.sg/open-data-licence).

Makers named for New Zealand are from Medsafe's [product details](https://www.medsafe.govt.nz/DbSearch/),
as read on 31 December 2026. They are Crown copyright, credited here under the
[site's terms](https://www.medsafe.govt.nz/other/siteinfo.asp), which ask for Medsafe's written
permission before any commercial use.

The map names all three, with these notices, on any page that shows such a row.

Makers of unfinished drugs are from FDA's drug listing, as read on 30 December 2026. Data provided by
the U.S. Food and Drug Administration (https://open.fda.gov). It is in the public domain under
[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/), and FDA endorses nothing here.
