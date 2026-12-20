# Changelog

## 1.0.0 - 2026-12-20

Initial release.

* Offline audit of one Amazon Seller Central settlement
  report, flat file V2 as delivered (tab separated) or a
  CSV copy, delimiter auto-detected from the header. The
  amount column plus one of transaction type, order id,
  or amount description is required; a file without them
  is rejected with exit 2. Header matching is
  case-insensitive and folds underscores, hyphens, and
  parentheses to spaces. The summary row shape is read
  directly: a row with a total amount but no transaction
  type and no line amount is the settlement summary, and
  detail rows inherit the current settlement. Absent
  optional columns switch their checks off.
* Money is Decimal end to end. Amounts accept thousands
  commas, currency symbols and codes, trailing minus,
  and accounting parentheses. Dates accept ISO 8601,
  Amazon posted-date-time with a zone abbreviation, and
  common export forms with slash dates read month first.
* Errors: detail lines not summing to the stated
  settlement total, conflicting or unreadable stated
  totals, negative payout, duplicate transaction lines
  (same order, amount type, description, and amount),
  refunded principal over the original sale, Order and
  Refund lines with no order id, chargebacks with no
  order id, mixed currencies inside one settlement,
  future posted dates, invalid or missing amounts,
  invalid dates and quantities, malformed rows.
* Warnings: refunds with no sale in the file, fee rate
  outliers per SKU (net fees over a share of item
  price), reserve holds, repeated small adjustment or
  reimbursement lines, principal lines with zero or
  missing quantity, principal lines with no SKU, posted
  dates outside the settlement period, sign anomalies,
  zero amount lines, missing posted dates, unknown
  transaction types.
* Report: line, settlement, order, and SKU counts,
  gross sales, refunds, fees, net, stated total, refund
  and fee rates, currency, transaction type, amount
  type, and fulfillment breakdowns, fee totals by amount
  description ranked largest first, top SKUs by sales,
  per-settlement table, per-order health table ranked
  riskiest first, findings by code, findings grouped by
  code. JSON money totals are exact two place strings.
* Flags: `--format text|json|csv`, `--json`, `--check`,
  `--strict`, `--fail-on error|warning|never`,
  `--tolerance`, `--max-fee-rate`, `--leak-count`,
  `--leak-max-amount`, `--as-of`, `--verbose`,
  `--max-examples`, `--out`. Exit codes 0 clean at the
  fail level, 1 findings at or above it, 2 file or
  usage error.
* Samples: `samples/clean.csv` (12 lines, health 100,
  exit 0), `samples/warnings-only.csv` (12 lines, 0
  errors, 6 warnings, health 90, exit 0 by default and 1
  with `--strict`), `samples/sample.tsv` (21 data rows,
  one malformed, 20 lines, 10 errors, 7 warnings, health
  43, exit 1), all run with `--as-of 2026-12-19`.
* Judgment calls: a refund with no sale in the file is a
  warning because the sale may sit in an earlier
  settlement; duplicates need an order id so repeated
  account level lines fall to the leak check; quantity
  is judged on principal lines only because fee lines
  leave it blank; the fee rate is per SKU net of refund
  fee credits against item price; currency mixing is
  judged inside one settlement; thresholds are strict,
  exactly at the limit is not flagged.
* Zero dependencies, Python 3.9 or newer. 142 tests.
