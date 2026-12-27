# SG&A from its two halves, and the filer's own G&A line (stream S2, critic CR-6, 2026-12-27)

For CLAUDE.md, under the cost architecture (R2 to R4).

- **SG&A is the sum of selling and marketing and general and administrative cost where a filer
  tags no combined figure** (`companyfacts.sga_from_parts`). BioNTech tags the two halves under
  IFRS concepts the line did not read, so it had no SG&A on file; Lantheus's SG&A read its
  general and administrative cost alone. A period the combined concept carries is left as
  filed, and a company with nothing on sale reads its general and administrative cost as
  before. Both halves are stored as reference lines (`SellingAndMarketingExpense`,
  `GeneralAndAdministrativeExpense`).
- **Where the SG&A is the sum of the two halves, the company carries the filer's own general
  and administrative line** (`cost_structure.own_halves`), not 40.7% of the sum, and its
  products the selling rest: decision D2, brought forward for these filers by the owner on
  2026-12-27. The halves must be read off the same twelve months as the whole and add up to it
  within half a million. `company()` returns the line as `admin`, with `admin_only` set, and
  `company_bridge` and `for_asset` read `admin` where it is given. Whether the business is at
  scale is still read on the whole SG&A. Only BioNTech and Lantheus reach it today; Axsome's
  SG&A holds $67mm more than its halves and keeps the pooled share.
