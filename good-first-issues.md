# Good first issues

Seeded issues for new contributors. File each one on GitHub with
the `good first issue` and `help wanted` labels.

## 1. Add a second-file diff mode

Title: Add a diff mode comparing two settlement reports

Description: Add a `--diff OLD.txt` flag that compares two
settlement reports by order id and amount description and
reports lines added, lines removed, and orders whose net
changed between periods. A seller who downloads the same
settlement twice, or compares consecutive periods, then
answers "what moved and by how much" without a spreadsheet
join. The normal audit of the new file still runs.

Difficulty: Medium

Acceptance criteria: diffing the messy sample against the
clean file lists added and removed order ids; a changed
net on a shared order is reported with old and new values;
JSON gains a `diff` block; running without `--diff` is
byte-identical to today; tests cover added, removed,
changed and unchanged.

## 2. Break fees down by SKU

Title: Report per-SKU sales, fees, refunds and net

Description: The summary ranks fee totals by description
and top SKUs by sales, and flags a SKU whose fee rate
passes the limit, but it never shows the full per-SKU
table, so the SKU quietly losing money on every sale
hides behind a healthy store total. Report per SKU:
units, gross sales, fees, refunds, net, and fee rate, in
the text and JSON reports, ranked by net ascending so the
worst SKU prints first.

Difficulty: Easy

Acceptance criteria: a fixture with two SKUs reports the
exact per-SKU numbers; files without a SKU column report
exactly as before; JSON gains a `per_sku` block only when
the column exists; tests cover the two-SKU fixture and
the absent column.

## 3. Accept the Date Range Transactions report

Title: Audit the Date Range Transactions CSV as well as the flat file

Description: Many sellers download the Date Range
Transactions report instead of the settlement flat file.
It carries date, type, order id, sku, quantity, product
sales, selling fees, fba fees, other, and total in wide
columns rather than one amount per line. Accept that
shape by mapping each wide row onto the same checks:
duplicate order lines, refunds over the sale, fee rate
per SKU, and a total column that does not equal the sum
of its parts. No new dependencies and no network.

Difficulty: Medium

Acceptance criteria: a Date Range fixture with a planted
duplicate and an over refund flags both; the flat file
samples report byte-identically to today; a file matching
neither shape is rejected with exit 2 naming both; tests
cover the wide shape, the part-sum mismatch, and the
rejection.

## 4. Warn on orders that net negative after fees

Title: Flag orders whose fees and refunds exceed the sale

Description: The audit flags a SKU whose fee rate passes
the limit across the whole file, but not the single order
that lost money: a sale whose commission, FBA fees, and
refund together exceed its principal. Add a warning when
one order nets below zero while its sale principal is
positive, naming the order, the principal, and the net,
so a seller can see which orders paid Amazon for the
privilege of shipping.

Difficulty: Easy

Acceptance criteria: a fixture with one money-losing
order warns once with the exact principal and net; an
order netting exactly zero stays quiet; the three bundled
samples report exactly as before unless a sample crosses
the line, in which case README numbers are updated in the
same change; tests cover the boundary and a refund-driven
negative order.
