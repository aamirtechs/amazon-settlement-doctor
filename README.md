# amazon-settlement-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/amazon-settlement-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/amazon-settlement-doctor/issues)

A zero-dependency Python CLI that audits an Amazon Seller
Central settlement report offline. Amazon will happily pay
out a settlement whose detail lines do not sum to the
stated total, charge the same commission line twice,
refund more principal than the order ever sold for, hold
back a reserve, and drip small warehouse adjustments out
of the payout three at a time, and nobody notices until
the bookkeeper reconciles the period months later and the
numbers refuse to tie. Seller Central shows the
settlement as recorded. This tool audits the file itself
for the contradictions: totals that do not add up,
duplicate lines, over refunds, fee rates per SKU that eat
the margin, and chargebacks with no order to dispute
against.

It runs on your own machine, in CI, or inside a
reconciliation script, with no account, no API token and
no network. No order data leaves the machine, which
matters when the file carries every order id and amount
the store took in a period.

Money is Decimal end to end, never float, so a one cent
difference is a real cent and not rounding noise.

## Browser demo

Try it in the browser, with the messy sample preloaded: <https://aamirtechs.github.io/amazon-settlement-doctor/>. The demo runs 100% in your browser, nothing is uploaded, and its report matches the CLI output.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install amazon-settlement-doctor
```

Or run it straight from the source checkout:

```bash
python3 amazon_settlement_doctor.py samples/sample.tsv --as-of 2026-12-19
```

## Input

The settlement report flat file V2 as Seller Central
delivers it, one transaction line per row, tab separated,
or a CSV copy saved from a spreadsheet. The delimiter is
auto-detected from the header (tab, comma, semicolon, or
pipe). The required columns are `amount` plus at least one
of `transaction-type`, `order-id`, or
`amount-description`; a file without them is rejected
with exit 2. Optional columns the checks use when
present: `settlement-id`, `settlement-start-date`,
`settlement-end-date`, `deposit-date`, `total-amount`,
`currency`, `transaction-type`, `order-id`, `amount-type`,
`amount-description`, `amount`, `fulfillment-id`,
`posted-date` (or `posted-date-time`), `sku`, and
`quantity-purchased`. Extra columns are ignored, so the
full flat file works as-is. An optional column that is
absent entirely switches its checks off instead of
flagging every row.

Header matching is case-insensitive, and underscores,
hyphens, and parentheses fold to spaces, so
`settlement-id`, `settlement_id`, and `Settlement ID` all
match.

In the flat file the summary fields (settlement id,
period dates, total amount) sit on the first row of each
settlement and the detail rows below leave them blank.
The tool reads that shape directly: a row with a total
amount but no transaction type and no line amount is the
summary row, and detail rows inherit the current
settlement until a new summary appears. A stated total
repeated on detail rows is also accepted.

Amounts accept plain numbers, thousands commas, a leading
currency symbol or code, a trailing minus, and accounting
parentheses. Dates accept ISO 8601 with or without a
timezone, Amazon's posted-date-time form with a trailing
zone abbreviation, and a few common export forms (slash
dates read month first, as Amazon US writes them).

Future posted dates are judged as of now by default.
`--as-of YYYY-MM-DD` pins the audit date, which is how
the bundled samples are run below so their numbers never
drift.

## Usage

```bash
# Audit a settlement report (exit 1 if any error is found)
python3 amazon_settlement_doctor.py settlement.txt

# CI gate: fail on warnings too
python3 amazon_settlement_doctor.py settlement.txt --strict

# Allow five cents of drift before a total is flagged
python3 amazon_settlement_doctor.py settlement.txt --tolerance 0.05

# Flag SKUs whose fees pass 35 percent of item price
python3 amazon_settlement_doctor.py settlement.txt --max-fee-rate 0.35

# Machine-readable findings for a fixing spreadsheet
python3 amazon_settlement_doctor.py settlement.txt --format csv --out findings.csv
python3 amazon_settlement_doctor.py settlement.txt --json

# Read from stdin
cat settlement.txt | python3 amazon_settlement_doctor.py -
```

| Flag | Default | Meaning |
| --- | --- | --- |
| `settlement_file` | required | Settlement report path, or `-` for stdin |
| `--format text\|json\|csv` | `text` | Report format; csv is one finding per row |
| `--json` | off | Shortcut for `--format json` |
| `--check` | off | CI gate: exit 1 when any error is found |
| `--strict` | off | Exit 1 on warnings as well as errors |
| `--fail-on error\|warning\|never` | `error` | Fail level; `--strict` and `--check` override it |
| `--tolerance AMOUNT` | `0.01` | Money difference allowed before a total or refund mismatch is flagged |
| `--max-fee-rate FRACTION` | `0.50` | Fees as a share of item price above which a SKU is flagged |
| `--leak-count N` | `3` | Repeated small adjustment lines of one description before a leak is flagged; 0 switches it off |
| `--leak-max-amount AMOUNT` | `5.00` | Largest absolute amount that still counts as a small adjustment line |
| `--as-of YYYY-MM-DD` | now | Judge future posted dates as of this date |
| `--verbose` | off | Show every finding, not just examples |
| `--max-examples N` | `5` | Example findings per check code in text mode |
| `--out FILE` | stdout | Write the report to a file |

Exit codes: 0 clean at the fail level, 1 findings at or
above the fail level, 2 file or usage error (missing
file, or no amount column, so the file is not a
settlement report).

## Example

Real output from the bundled messy sample
(`samples/sample.tsv`, 21 data rows, one of them
malformed, so 20 detail lines), first 45 lines:

```text
amazon-settlement-doctor 1.0.0
Lines: 20  Settlements: 1  Orders: 9  SKUs: 10
Audit date: 2026-12-19 00:00  Tolerance: 0.01  Max fee rate: 50.0%
Health score: 42/100
Errors: 10  Warnings: 8
Gross sales: 280.00  Refunds: 63.00  Fees: 36.00  Net: 75.50
Stated total: 175.50
Refund rate: 22.5% of gross sales  Fee rate: 12.9% of gross sales
Currencies: USD x19, EUR x1

Transaction types:
  order                    13
  adjustment               3
  refund                   2
  chargeback               1
  other transaction        1
Amount types:
  ItemPrice                11
  Other                    5
  ItemFees                 4
Fulfillment:
  AFN                      20

Fee totals by description (largest first):
description                           total  lines
Commission                           -36.00      4

Top SKUs by sales:
  SKU-A: 80.00
  SKU-F: 60.00
  SKU-G: 40.00
  SKU-H: 35.00
  SKU-B: 30.00

Per-settlement table:
settlement            lines        net     stated errors warnings
STL-300                  20      75.50     175.50      9        8

Per-order health table (riskiest first):
order                sku               lines        net errors warnings score risk  
333-0000007-0000007  SKU-I                 2      -3.00      2        0    20 HIGH  
333-0000002-0000002  SKU-B                 2     -15.00      1        1    13 MEDIUM
333-0000001-0000001  SKU-A                 3      56.00      1        0    10 MEDIUM
333-0000004-0000004  SKU-F                 1      60.00      1        0    10 MEDIUM
333-0000006-0000006  SKU-H                 1      35.00      1        0    10 MEDIUM
```

The per-SKU table follows the order table. Findings
then print grouped by code, with the order
id, SKU, or settlement it belongs to and what is wrong.
The sample exits 1. Its 10 errors and 8 warnings cover
nearly every check in the tool: detail lines summing to
75.50 against a stated total of 175.50, a commission line
charged twice, a refund of 45.00 on a 30.00 sale, a
chargeback and an order line with no order id, a future
posted date, a EUR line inside a USD settlement, an
unreadable amount and date, and a malformed row, plus
warnings for a SKU whose fees take 90 percent of its item
price, a refund with no sale in the file, a 30.00 reserve
hold, three small warehouse adjustments, a principal line
with zero quantity, a line posted before the settlement
period, a negative order principal, and the order that
nets -15.00 after the 45.00 refund.

The other bundled samples:

* `samples/clean.csv` has 12 lines, 0 errors, 1 warning,
  health 99/100, exit 0 by default and exit 1 with
  `--strict`. The lines sum to the stated total of 81.91.
  The full refund on SKU-C leaves a net of -0.60 because
  only 2.40 of the 3.00 commission was credited back.
* `samples/warnings-only.csv`: 12 lines, 0 errors, 6
  warnings (a fee rate outlier, a refund with no sale in
  the file, a reserve hold, three repeated small
  adjustments, a line posted before the period, and a
  zero quantity principal), health 90/100, exit 0 by
  default and exit 1 with `--strict`.

## What it checks

Errors:

* `settlement-total-mismatch`: the detail lines do not
  sum to the stated settlement total, beyond
  `--tolerance` (default one cent). The payout and the
  lines behind it disagree.
* `conflicting-stated-total`, `invalid-total-amount`:
  one settlement carrying two different stated totals, or
  a stated total that is not a readable amount.
* `negative-payout`: the stated total (or the detail sum
  when no total is stated) is negative, so the period
  pays out nothing and the balance is carried as debt.
* `duplicate-line`: the same order id, amount type,
  amount description, and amount appearing again. The
  same fee charged twice is the classic case.
* `refund-exceeds-sale`: refunded principal for an order
  is more than the original sale principal in the file,
  beyond `--tolerance`.
* `missing-order-id`: an Order or Refund line with no
  order id, so it cannot be matched to an order.
* `chargeback-no-order`: a chargeback with no order id,
  so there is nothing to dispute it against.
* `currency-mixing`: more than one currency inside one
  settlement, so its lines cannot be summed as one
  payout.
* `future-posted-date`: a posted date after the audit
  date.
* `invalid-amount`, `missing-amount`: an amount that is
  not readable, or a detail line with no amount at all.
* `invalid-date`, `invalid-quantity`: a posted or period
  date that does not parse, or a quantity purchased that
  is not a whole number.
* `malformed-row`: more or fewer cells than the header,
  the sign of a shifted column. The row is skipped and
  reported.

Warnings:

* `refund-no-sale`: refund principal with no matching
  sale in this file. The sale may sit in an earlier
  settlement, but check the order was not refunded twice.
* `negative-order-net` flags an order with positive sale
  principal that nets below zero, even by one cent.
  The net includes every readable amount for the order
  across the file, including shipping and fee credits.
  The check skips orders with more than one recorded
  currency.
* `fee-rate-outlier`: net fees for a SKU pass
  `--max-fee-rate` (default 50 percent) of its item
  price. Fee credits on refunds net against fees.
* `reserve-hold`: money kept back from this payout as a
  reserve. Worth knowing before the deposit lands short.
* `repeated-adjustment-leak`: at least `--leak-count`
  (default 3) small adjustment or reimbursement lines
  of one description, each at most `--leak-max-amount`
  (default 5.00). One is noise; a run of them is a
  systematic leak with a name.
* `zero-quantity-amount`: a principal line carrying money
  but zero or missing quantity purchased. Only principal
  lines are judged, because fee lines leave quantity
  blank in the flat file.
* `missing-sku`: a principal line with no SKU, so its
  fees cannot be charged to a product.
* `outside-settlement-period`: a posted date before the
  settlement start or after the settlement end. A future
  date is the error above, never both.
* `sign-anomaly`: a negative order principal, a positive
  refund principal, or a positive fee on an order, each
  reading like a line recorded under the wrong
  transaction type.
* `zero-amount-line`, `missing-posted-date`,
  `unknown-transaction-type`: a line carrying no money,
  a line that cannot be placed in the period, or a
  transaction type Amazon does not normally write.

The summary also prints line, settlement, order, and SKU
counts, gross sales, refunds, fees, net, and the stated
total, refund rate and fee rate as shares of gross sales,
currency counts, transaction type and amount type
breakdowns, fulfillment counts, fee totals by amount
description ranked largest first, top SKUs by sales, a
per-settlement table (lines, net, stated, errors,
warnings), a per-order health table ranked riskiest
first (risk score 10 per error and 3 per warning; HIGH
at 20 or more, MEDIUM at 6 or more), and findings by
code. In JSON, money totals are exact two place strings,
never floats.

## Per-SKU totals

With a `sku` column, the text report and JSON
`summary.per_sku` list products by lowest net first,
breaking ties by SKU. Units and gross sales count only
positive order principal lines. Refunds count principal
only, and fee credits reduce fees. Net includes every
readable amount for the SKU, including shipping.
`fee_rate_percent` is fees divided by gross sales as a
percentage, or `null` (`-` in text) without sales.

Blank SKUs contribute to the overall totals only. If no
SKU has a readable amount, the JSON list is empty. Without
a SKU column, both reports omit the breakdown.

## Health score

```text
health = max(0, 100 - (100 * errors + 20 * warnings) // lines)
```

One error per line scores 0. A clean file scores 100.
The score is a triage number for comparing settlement
periods over time, not a grade.

## Judgment calls

* A refund with no sale in the file is a warning, not an
  error, because the sale often sits in the previous
  settlement. A refund larger than the sale that is in
  the file is an error, because no neighbouring period
  explains it.
* Duplicate detection needs an order id. Repeated
  account level lines (storage fees, adjustments) are
  normal, so they are judged by the adjustment leak
  check instead. Split shipments can produce a genuine
  duplicate-looking fee pair; the finding names both rows
  so a human can clear it in seconds.
* Quantity is judged on principal lines only. Fee lines
  leave quantity purchased blank in the flat file, so
  flagging them would bury the real zero quantity sales.
* The fee rate is per SKU across the whole file, net of
  refund fee credits, against item price principal only.
  Shipping income is not in the denominator, because the
  question is what the product itself keeps.
* Currency mixing is judged inside one settlement, not
  across the file, because a multi marketplace account
  legitimately settles in several currencies. The
  summary row currency is not counted; only detail lines
  vote.
* Thresholds are strict: fees at exactly the max rate
  are not flagged, a total off by exactly the tolerance
  is not flagged, and period boundary dates are inside
  the period. All thresholds are flags.
* Optional columns that are absent entirely switch their
  checks off: no quantity column means no quantity
  findings, and likewise for SKU, posted date, and the
  rest.
* The audit date defaults to now, and `--as-of` pins it,
  so an old settlement can be re-audited later with the
  same answer.

## Development

```bash
python3 -m unittest discover -s tests
```

147 tests, zero dependencies. Samples live in `samples/`
and are covered by the test suite, so the numbers in this
README cannot drift silently.

## License

MIT. Copyright (c) 2026 Amir Hussain.
