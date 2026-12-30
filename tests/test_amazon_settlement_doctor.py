"""Tests for amazon_settlement_doctor."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import amazon_settlement_doctor as doctor

AS_OF = datetime(2026, 12, 19, tzinfo=timezone.utc)
SAMPLES = os.path.join(os.path.dirname(__file__), "..", "samples")

HEADERS = [
    "settlement-id", "settlement-start-date",
    "settlement-end-date", "deposit-date", "total-amount",
    "currency", "transaction-type", "order-id",
    "amount-type", "amount-description", "amount",
    "fulfillment-id", "posted-date", "sku",
    "quantity-purchased",
]


def make_row(**overrides):
    row = {header: "" for header in HEADERS}
    row.update({
        "settlement-id": "STL-1",
        "currency": "USD",
        "fulfillment-id": "AFN",
        "posted-date": "2026-12-05",
    })
    row.update(overrides)
    return row


def sale(order="ORD-1", amount="100.00", sku="SKU-A", qty="1",
         posted="2026-12-05", **extra):
    row = make_row(**{
        "transaction-type": "Order", "order-id": order,
        "amount-type": "ItemPrice",
        "amount-description": "Principal", "amount": amount,
        "sku": sku, "quantity-purchased": qty,
        "posted-date": posted})
    row.update(extra)
    return row


def fee(order="ORD-1", amount="-15.00", sku="SKU-A",
        description="Commission", posted="2026-12-05", **extra):
    row = make_row(**{
        "transaction-type": "Order", "order-id": order,
        "amount-type": "ItemFees",
        "amount-description": description, "amount": amount,
        "sku": sku, "posted-date": posted})
    row.update(extra)
    return row


def refund(order="ORD-1", amount="-100.00", sku="SKU-A", qty="1",
           posted="2026-12-08", **extra):
    row = make_row(**{
        "transaction-type": "Refund", "order-id": order,
        "amount-type": "ItemPrice",
        "amount-description": "Principal", "amount": amount,
        "sku": sku, "quantity-purchased": qty,
        "posted-date": posted})
    row.update(extra)
    return row


def make_text(rows, stated="auto", delimiter=",",
              start="2026-12-01", end="2026-12-14",
              headers=None, summary_settlement="STL-1"):
    headers = headers or HEADERS
    lines = [delimiter.join(headers)]
    if stated is not None:
        if stated == "auto":
            total = Decimal("0")
            for row in rows:
                value, valid = doctor.parse_money(row.get("amount", ""))
                if valid and value is not None:
                    total += value
            stated = doctor.money_text(total)
        summary = {header: "" for header in headers}
        summary.update({
            "settlement-id": summary_settlement,
            "settlement-start-date": start,
            "settlement-end-date": end,
            "deposit-date": "2026-12-16",
            "total-amount": stated,
            "currency": "USD",
        })
        lines.append(delimiter.join(
            summary.get(h) or summary.get(
                h.replace("_", "-")) or summary.get(
                h.lower().replace(" ", "-"), "")
            for h in headers))
    for row in rows:
        lines.append(delimiter.join(str(row.get(
            h, row.get(h.replace("_", "-"),
                       row.get(h.lower().replace(" ", "-"), ""))))
            for h in headers))
    return "\n".join(lines) + "\n"


def audit_text(text, **opt_overrides):
    opts = doctor.default_opts()
    opts.update(opt_overrides)
    lines, settlements, findings = doctor.parse_settlement_text(
        text, AS_OF)
    findings.extend(doctor.audit(lines, settlements, AS_OF, opts))
    summary = doctor.summarize(lines, settlements, findings)
    return lines, settlements, findings, summary


def codes(findings):
    return [finding.code for finding in findings]


def run_cli(argv):
    out = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = doctor.main(argv)
    return code, out.getvalue(), err.getvalue()


class ParseMoneyTests(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(doctor.parse_money("12.34"),
                         (Decimal("12.34"), True))

    def test_negative(self):
        self.assertEqual(doctor.parse_money("-12.34"),
                         (Decimal("-12.34"), True))

    def test_empty(self):
        self.assertEqual(doctor.parse_money(""), (None, True))

    def test_none(self):
        self.assertEqual(doctor.parse_money(None), (None, True))

    def test_thousands_comma(self):
        self.assertEqual(doctor.parse_money("1,234.56"),
                         (Decimal("1234.56"), True))

    def test_dollar_sign(self):
        self.assertEqual(doctor.parse_money("$12.00"),
                         (Decimal("12.00"), True))

    def test_currency_code(self):
        self.assertEqual(doctor.parse_money("USD 12.00"),
                         (Decimal("12.00"), True))

    def test_parentheses_negative(self):
        self.assertEqual(doctor.parse_money("(12.00)"),
                         (Decimal("-12.00"), True))

    def test_trailing_minus(self):
        self.assertEqual(doctor.parse_money("12.00-"),
                         (Decimal("-12.00"), True))

    def test_word_invalid(self):
        self.assertEqual(doctor.parse_money("abc"), (None, False))

    def test_bare_minus_invalid(self):
        self.assertEqual(doctor.parse_money("-"), (None, False))

    def test_decimal_exactness(self):
        value, _ = doctor.parse_money("0.10")
        other, _ = doctor.parse_money("0.20")
        self.assertEqual(value + other, Decimal("0.30"))

    def test_zero(self):
        self.assertEqual(doctor.parse_money("0.00"),
                         (Decimal("0.00"), True))


class ParseQuantityTests(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(doctor.parse_quantity("3"), (3, True))

    def test_empty(self):
        self.assertEqual(doctor.parse_quantity(""), (None, True))

    def test_zero(self):
        self.assertEqual(doctor.parse_quantity("0"), (0, True))

    def test_negative_invalid(self):
        self.assertEqual(doctor.parse_quantity("-1"), (None, False))

    def test_fraction_invalid(self):
        self.assertEqual(doctor.parse_quantity("1.5"), (None, False))

    def test_integral_decimal(self):
        self.assertEqual(doctor.parse_quantity("2.0"), (2, True))

    def test_word_invalid(self):
        self.assertEqual(doctor.parse_quantity("two"), (None, False))


class ParseTimestampTests(unittest.TestCase):
    def test_iso_date(self):
        parsed = doctor.parse_timestamp("2026-12-05")
        self.assertEqual(parsed.day, 5)

    def test_iso_datetime(self):
        parsed = doctor.parse_timestamp("2026-12-05 10:30:00")
        self.assertEqual(parsed.hour, 10)

    def test_amazon_zone_abbreviation(self):
        parsed = doctor.parse_timestamp("2026-12-05 10:30:00 UTC")
        self.assertIsNotNone(parsed)

    def test_trailing_z(self):
        self.assertIsNotNone(
            doctor.parse_timestamp("2026-12-05T10:30:00Z"))

    def test_us_date(self):
        parsed = doctor.parse_timestamp("12/05/2026")
        self.assertEqual((parsed.month, parsed.day), (12, 5))

    def test_month_name(self):
        parsed = doctor.parse_timestamp("5 Dec 2026")
        self.assertEqual(parsed.day, 5)

    def test_empty(self):
        self.assertIsNone(doctor.parse_timestamp(""))

    def test_garbage(self):
        self.assertIsNone(doctor.parse_timestamp("not-a-date"))

    def test_naive_read_as_utc(self):
        parsed = doctor.parse_timestamp("2026-12-05")
        self.assertEqual(parsed.tzinfo, timezone.utc)


class HeaderAndDelimiterTests(unittest.TestCase):
    def test_detect_tab(self):
        self.assertEqual(
            doctor.detect_delimiter("a\tb\tc"), "\t")

    def test_detect_comma(self):
        self.assertEqual(doctor.detect_delimiter("a,b,c"), ",")

    def test_detect_semicolon(self):
        self.assertEqual(doctor.detect_delimiter("a;b;c"), ";")

    def test_detect_none_defaults_comma(self):
        self.assertEqual(doctor.detect_delimiter("abc"), ",")

    def test_normalize_header_underscore(self):
        self.assertEqual(doctor.normalize_header("settlement_id"),
                         "settlement id")

    def test_normalize_header_case_and_hyphen(self):
        self.assertEqual(doctor.normalize_header("Settlement-ID"),
                         "settlement id")

    def test_underscore_headers_parse(self):
        headers = [h.replace("-", "_") for h in HEADERS]
        _, _, findings, summary = audit_text(
            make_text([sale()], headers=headers))
        self.assertEqual(summary["lines"], 1)
        self.assertEqual(findings, [])

    def test_space_headers_parse(self):
        headers = [h.replace("-", " ").title() for h in HEADERS]
        _, _, findings, _ = audit_text(
            make_text([sale()], headers=headers))
        self.assertEqual(findings, [])

    def test_tsv_parses(self):
        _, _, findings, summary = audit_text(
            make_text([sale(), fee()], delimiter="\t"))
        self.assertEqual(summary["lines"], 2)
        self.assertEqual(findings, [])

    def test_bom_header(self):
        text = "\ufeff" + make_text([sale()])
        _, _, findings, _ = audit_text(text)
        self.assertEqual(findings, [])

    def test_missing_amount_column_rejected(self):
        with self.assertRaises(ValueError):
            doctor.parse_settlement_text("a,b\n1,2\n", AS_OF)

    def test_empty_file_rejected(self):
        with self.assertRaises(ValueError):
            doctor.parse_settlement_text("", AS_OF)

    def test_blank_rows_skipped(self):
        text = make_text([sale()]) + "\n\n"
        _, _, findings, summary = audit_text(text)
        self.assertEqual(summary["lines"], 1)
        self.assertEqual(findings, [])

    def test_malformed_row_reported_and_skipped(self):
        text = make_text([sale()]) + "only,three,cells\n"
        _, _, findings, summary = audit_text(text)
        self.assertIn("malformed-row", codes(findings))
        self.assertEqual(summary["lines"], 1)


class SettlementTotalTests(unittest.TestCase):
    def test_matching_total_clean(self):
        _, _, findings, _ = audit_text(make_text([sale(), fee()]))
        self.assertEqual(findings, [])

    def test_mismatch_flagged(self):
        _, _, findings, _ = audit_text(
            make_text([sale()], stated="90.00"))
        self.assertIn("settlement-total-mismatch", codes(findings))

    def test_mismatch_is_error(self):
        _, _, findings, _ = audit_text(
            make_text([sale()], stated="90.00"))
        finding = findings[0]
        self.assertEqual(finding.severity, "error")

    def test_within_tolerance_not_flagged(self):
        _, _, findings, _ = audit_text(
            make_text([sale()], stated="100.01"))
        self.assertNotIn("settlement-total-mismatch",
                         codes(findings))

    def test_custom_tolerance(self):
        _, _, findings, _ = audit_text(
            make_text([sale()], stated="99.50"),
            tolerance=Decimal("1.00"))
        self.assertNotIn("settlement-total-mismatch",
                         codes(findings))

    def test_no_stated_total_no_mismatch(self):
        _, _, findings, _ = audit_text(
            make_text([sale()], stated=None))
        self.assertNotIn("settlement-total-mismatch",
                         codes(findings))

    def test_negative_stated_total(self):
        rows = [fee(amount="-150.00")]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertIn("negative-payout", codes(findings))

    def test_negative_net_no_stated_total(self):
        _, _, findings, _ = audit_text(
            make_text([fee(amount="-150.00")], stated=None))
        self.assertIn("negative-payout", codes(findings))

    def test_conflicting_stated_totals(self):
        rows = [sale(**{"total-amount": "100.00"})]
        text = make_text(rows, stated="90.00")
        _, _, findings, _ = audit_text(text)
        self.assertIn("conflicting-stated-total", codes(findings))

    def test_invalid_stated_total(self):
        _, _, findings, _ = audit_text(
            make_text([sale()], stated="lots"))
        self.assertIn("invalid-total-amount", codes(findings))

    def test_summary_row_not_a_line(self):
        _, _, _, summary = audit_text(make_text([sale(), fee()]))
        self.assertEqual(summary["lines"], 2)
        self.assertEqual(summary["stated_total"], "85.00")

    def test_detail_rows_inherit_settlement(self):
        rows = [sale(), fee()]
        for row in rows:
            row["settlement-id"] = ""
        _, _, findings, summary = audit_text(make_text(rows))
        self.assertEqual(findings, [])
        self.assertEqual(summary["settlements"], 1)


class DuplicateTests(unittest.TestCase):
    def test_duplicate_fee_flagged(self):
        _, _, findings, _ = audit_text(
            make_text([sale(), fee(), fee()]))
        self.assertEqual(codes(findings).count("duplicate-line"), 1)

    def test_different_amount_not_duplicate(self):
        _, _, findings, _ = audit_text(
            make_text([sale(), fee(), fee(amount="-16.00")]))
        self.assertNotIn("duplicate-line", codes(findings))

    def test_different_order_not_duplicate(self):
        rows = [sale(), sale(order="ORD-2"), fee(), fee(order="ORD-2")]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertNotIn("duplicate-line", codes(findings))

    def test_no_order_lines_not_duplicate(self):
        rows = [make_row(**{
            "transaction-type": "other-transaction",
            "amount-type": "Other",
            "amount-description": "Storage Fee",
            "amount": "-2.00"}) for _ in range(2)]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertNotIn("duplicate-line", codes(findings))

    def test_triple_counts_two(self):
        _, _, findings, _ = audit_text(
            make_text([sale(), fee(), fee(), fee()]))
        self.assertEqual(codes(findings).count("duplicate-line"), 2)


class RefundTests(unittest.TestCase):
    def test_full_refund_clean(self):
        _, _, findings, _ = audit_text(
            make_text([sale(), refund()]))
        self.assertEqual(findings, [])

    def test_partial_refund_clean(self):
        _, _, findings, _ = audit_text(
            make_text([sale(), refund(amount="-40.00")]))
        self.assertEqual(findings, [])

    def test_refund_exceeds_sale(self):
        _, _, findings, _ = audit_text(
            make_text([sale(), refund(amount="-120.00")]))
        self.assertIn("refund-exceeds-sale", codes(findings))

    def test_two_refunds_together_exceed(self):
        rows = [sale(), refund(amount="-60.00"),
                refund(amount="-60.00", posted="2026-12-09")]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertIn("refund-exceeds-sale", codes(findings))

    def test_refund_no_sale_warning(self):
        _, _, findings, _ = audit_text(make_text([sale(order="ORD-2", amount="200.00"), refund()]))
        finding = [f for f in findings
                   if f.code == "refund-no-sale"][0]
        self.assertEqual(finding.severity, "warning")

    def test_refund_no_sale_not_exceeds(self):
        _, _, findings, _ = audit_text(make_text([sale(order="ORD-2", amount="200.00"), refund()]))
        self.assertNotIn("refund-exceeds-sale", codes(findings))

    def test_refund_within_tolerance(self):
        _, _, findings, _ = audit_text(
            make_text([sale(), refund(amount="-100.01")]))
        self.assertNotIn("refund-exceeds-sale", codes(findings))

    def test_positive_refund_sign_anomaly(self):
        rows = [sale(amount="200.00"), refund(amount="50.00")]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertIn("sign-anomaly", codes(findings))


class NegativeOrderNetTests(unittest.TestCase):
    def test_fees_leave_one_order_a_cent_under(self):
        rows = [sale(amount="10.00"), fee(amount="-1.50"),
                fee(description="FBAPerUnitFulfillmentFee",
                    amount="-8.51"), sale(order="ORD-2", amount="40.00")]
        _, _, findings, summary = audit_text(make_text(rows))
        self.assertEqual(summary["net_total"], "39.99")
        self.assertEqual(codes(findings), ["negative-order-net"])
        finding = findings[0]
        self.assertEqual(finding.subject, "ORD-1")
        self.assertEqual(finding.severity, "warning")
        self.assertEqual(finding.line, 3)
        self.assertIn("10.00", finding.message)
        self.assertIn("-0.01", finding.message)
        self.assertEqual(summary["per_order"][0]["score"], 3)
        self.assertEqual(summary["per_settlement"][0]["warnings"], 1)

    def test_refund_fee_credit_at_break_even(self):
        for credit, expected in (("14.99", ["negative-order-net"]),
                                 ("15.00", []), ("15.01", [])):
            with self.subTest(credit=credit):
                rows = [sale(amount="60.00"), sale(amount="40.00"),
                        fee(), refund(), fee(amount=credit, **{
                            "transaction-type": "Refund"}),
                        sale(order="ORD-2")]
                _, _, findings, _ = audit_text(make_text(rows))
                self.assertEqual(codes(findings), expected)
                if expected:
                    self.assertIn("100.00", findings[0].message)
                    self.assertIn("-0.01", findings[0].message)

    def test_needs_order_id_and_positive_sale(self):
        for rows in ([refund()], [fee()], [sale(amount="0"), fee()],
                     [sale(amount="-1")], [sale(amount="bad"), fee()],
                     [sale(amount=""), fee()],
                     [sale(order="", amount="1"), fee(order="")]):
            with self.subTest(rows=rows):
                _, _, findings, _ = audit_text(make_text(rows))
                self.assertNotIn("negative-order-net", codes(findings))

    def test_shipping_counts_without_sku_or_currency(self):
        headers = ["transaction-type", "order-id",
                   "amount-description", "amount"]
        rows = [fee(), sale(amount="10.00"), sale(order="ORD-2")]
        _, _, findings, _ = audit_text(make_text(
            rows, headers=headers, stated=None))
        self.assertEqual(codes(findings), ["negative-order-net"])
        self.assertEqual(findings[0].line, 3)
        rows.append(sale(amount="5.00", **{"amount-description": "Shipping"}))
        _, _, findings, _ = audit_text(make_text(
            rows, headers=headers, stated=None))
        self.assertEqual(findings, [])

    def test_mixed_currencies_on_one_order(self):
        rows = [sale(amount="10.00"), fee(currency="EUR")]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertIn("currency-mixing", codes(findings))
        self.assertNotIn("negative-order-net", codes(findings))


class FeeRateTests(unittest.TestCase):
    def test_normal_fee_rate_clean(self):
        _, _, findings, _ = audit_text(make_text([sale(), fee()]))
        self.assertNotIn("fee-rate-outlier", codes(findings))

    def test_high_fee_rate_flagged(self):
        _, _, findings, _ = audit_text(
            make_text([sale(), fee(amount="-60.00")]))
        self.assertIn("fee-rate-outlier", codes(findings))

    def test_exactly_at_limit_not_flagged(self):
        _, _, findings, _ = audit_text(
            make_text([sale(), fee(amount="-50.00")]))
        self.assertNotIn("fee-rate-outlier", codes(findings))

    def test_custom_max_fee_rate(self):
        _, _, findings, _ = audit_text(
            make_text([sale(), fee(amount="-20.00")]),
            max_fee_rate=Decimal("0.10"))
        self.assertIn("fee-rate-outlier", codes(findings))

    def test_fee_credits_net_against_fees(self):
        rows = [sale(), fee(amount="-60.00"),
                refund(amount="-100.00"),
                make_row(**{
                    "transaction-type": "Refund",
                    "order-id": "ORD-1",
                    "amount-type": "ItemFees",
                    "amount-description": "Commission",
                    "amount": "48.00", "sku": "SKU-A",
                    "posted-date": "2026-12-08"})]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertNotIn("fee-rate-outlier", codes(findings))

    def test_no_sales_no_outlier(self):
        _, _, findings, _ = audit_text(
            make_text([fee(amount="-60.00")]))
        self.assertNotIn("fee-rate-outlier", codes(findings))

    def test_outlier_subject_is_sku(self):
        _, _, findings, _ = audit_text(
            make_text([sale(), fee(amount="-60.00")]))
        finding = [f for f in findings
                   if f.code == "fee-rate-outlier"][0]
        self.assertEqual(finding.subject, "SKU-A")


class ReserveAndAdjustmentTests(unittest.TestCase):
    def reserve(self, amount="-25.00"):
        return make_row(**{
            "transaction-type": "other-transaction",
            "amount-type": "Other",
            "amount-description": "Reserve Hold",
            "amount": amount})

    def adjustment(self, amount="-1.00", posted="2026-12-05",
                   description="Inventory Adjustment"):
        return make_row(**{
            "transaction-type": "Adjustment",
            "amount-type": "Other",
            "amount-description": description,
            "amount": amount, "posted-date": posted})

    def test_reserve_hold_warning(self):
        _, _, findings, _ = audit_text(
            make_text([sale(), self.reserve()]))
        self.assertIn("reserve-hold", codes(findings))

    def test_reserve_release_not_flagged(self):
        _, _, findings, _ = audit_text(
            make_text([sale(), self.reserve(amount="25.00")]))
        self.assertNotIn("reserve-hold", codes(findings))

    def test_repeated_adjustments_flagged(self):
        rows = [sale(), self.adjustment(),
                self.adjustment(amount="-2.00"),
                self.adjustment(amount="-3.00")]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertIn("repeated-adjustment-leak", codes(findings))

    def test_two_adjustments_not_flagged(self):
        rows = [sale(), self.adjustment(),
                self.adjustment(amount="-2.00")]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertNotIn("repeated-adjustment-leak",
                         codes(findings))

    def test_large_adjustments_not_leak(self):
        rows = [sale()] + [
            self.adjustment(amount="-50.00",
                            posted="2026-12-0%d" % day)
            for day in (5, 6, 7)]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertNotIn("repeated-adjustment-leak",
                         codes(findings))

    def test_leak_count_zero_switches_off(self):
        rows = [sale(), self.adjustment(),
                self.adjustment(amount="-2.00"),
                self.adjustment(amount="-3.00")]
        _, _, findings, _ = audit_text(make_text(rows),
                                       leak_count=0)
        self.assertNotIn("repeated-adjustment-leak",
                         codes(findings))

    def test_leak_max_amount_flag(self):
        rows = [sale(), self.adjustment(amount="-9.00"),
                self.adjustment(amount="-8.00"),
                self.adjustment(amount="-7.00")]
        _, _, findings, _ = audit_text(
            make_text(rows), leak_max_amount=Decimal("10.00"))
        self.assertIn("repeated-adjustment-leak", codes(findings))

    def test_reimbursement_lines_count(self):
        rows = [sale()] + [
            self.adjustment(amount="1.00",
                            description="FBA Inventory "
                                        "Reimbursement",
                            posted="2026-12-0%d" % day)
            for day in (5, 6, 7)]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertIn("repeated-adjustment-leak", codes(findings))

    def test_different_descriptions_not_grouped(self):
        rows = [sale(),
                self.adjustment(description="Adjustment A"),
                self.adjustment(description="Adjustment B"),
                self.adjustment(description="Adjustment C")]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertNotIn("repeated-adjustment-leak",
                         codes(findings))


class LineQualityTests(unittest.TestCase):
    def test_zero_quantity_principal(self):
        _, _, findings, _ = audit_text(make_text([sale(qty="0")]))
        self.assertIn("zero-quantity-amount", codes(findings))

    def test_missing_quantity_principal(self):
        _, _, findings, _ = audit_text(make_text([sale(qty="")]))
        self.assertIn("zero-quantity-amount", codes(findings))

    def test_fee_line_blank_quantity_fine(self):
        _, _, findings, _ = audit_text(make_text([sale(), fee()]))
        self.assertNotIn("zero-quantity-amount", codes(findings))

    def test_invalid_quantity(self):
        _, _, findings, _ = audit_text(
            make_text([sale(qty="lots")]))
        self.assertIn("invalid-quantity", codes(findings))

    def test_missing_sku_principal(self):
        _, _, findings, _ = audit_text(make_text([sale(sku="")]))
        self.assertIn("missing-sku", codes(findings))

    def test_missing_order_id_order_row(self):
        _, _, findings, _ = audit_text(
            make_text([sale(order="")]))
        self.assertIn("missing-order-id", codes(findings))

    def test_missing_order_id_refund_row(self):
        rows = [sale(), refund(order="")]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertIn("missing-order-id", codes(findings))

    def test_chargeback_no_order(self):
        row = make_row(**{
            "transaction-type": "Chargeback",
            "amount-type": "Other",
            "amount-description": "Chargeback",
            "amount": "-55.00"})
        _, _, findings, _ = audit_text(make_text([sale(), row]))
        self.assertIn("chargeback-no-order", codes(findings))

    def test_chargeback_with_order_clean(self):
        row = make_row(**{
            "transaction-type": "Chargeback",
            "order-id": "ORD-1",
            "amount-type": "Other",
            "amount-description": "Chargeback",
            "amount": "-55.00"})
        _, _, findings, _ = audit_text(make_text([sale(), row]))
        self.assertNotIn("chargeback-no-order", codes(findings))

    def test_invalid_amount(self):
        _, _, findings, _ = audit_text(
            make_text([sale(amount="abc")], stated="0.00"))
        self.assertIn("invalid-amount", codes(findings))

    def test_missing_amount(self):
        _, _, findings, _ = audit_text(
            make_text([sale(amount="")], stated="0.00"))
        self.assertIn("missing-amount", codes(findings))

    def test_zero_amount_warning(self):
        _, _, findings, _ = audit_text(
            make_text([sale(amount="0.00")]))
        self.assertIn("zero-amount-line", codes(findings))

    def test_unknown_transaction_type(self):
        row = make_row(**{
            "transaction-type": "mystery-event",
            "amount-type": "Other",
            "amount-description": "Something",
            "amount": "5.00"})
        _, _, findings, _ = audit_text(make_text([sale(), row]))
        self.assertIn("unknown-transaction-type", codes(findings))

    def test_negative_order_principal_sign(self):
        _, _, findings, _ = audit_text(
            make_text([sale(amount="-15.00")]))
        self.assertIn("sign-anomaly", codes(findings))

    def test_positive_fee_on_order_sign(self):
        _, _, findings, _ = audit_text(
            make_text([sale(), fee(amount="5.00")]))
        self.assertIn("sign-anomaly", codes(findings))

    def test_missing_posted_date(self):
        _, _, findings, _ = audit_text(
            make_text([sale(posted="")]))
        self.assertIn("missing-posted-date", codes(findings))

    def test_invalid_posted_date(self):
        _, _, findings, _ = audit_text(
            make_text([sale(posted="whenever")]))
        self.assertIn("invalid-date", codes(findings))


class DateAndCurrencyTests(unittest.TestCase):
    def test_future_posted_date(self):
        _, _, findings, _ = audit_text(
            make_text([sale(posted="2026-12-25")]))
        self.assertIn("future-posted-date", codes(findings))

    def test_future_not_also_outside_period(self):
        _, _, findings, _ = audit_text(
            make_text([sale(posted="2026-12-25")]))
        self.assertNotIn("outside-settlement-period",
                         codes(findings))

    def test_posted_on_audit_date_fine(self):
        _, _, findings, _ = audit_text(
            make_text([sale(posted="2026-12-19")],
                      end="2026-12-19"))
        self.assertNotIn("future-posted-date", codes(findings))

    def test_outside_period_before(self):
        _, _, findings, _ = audit_text(
            make_text([sale(posted="2026-11-20")]))
        self.assertIn("outside-settlement-period", codes(findings))

    def test_outside_period_after(self):
        _, _, findings, _ = audit_text(
            make_text([sale(posted="2026-12-15")]))
        self.assertIn("outside-settlement-period", codes(findings))

    def test_period_boundaries_inclusive(self):
        rows = [sale(posted="2026-12-01"),
                fee(posted="2026-12-14")]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertNotIn("outside-settlement-period",
                         codes(findings))

    def test_no_period_no_outside_check(self):
        text = make_text([sale(posted="2026-11-20")], stated=None)
        _, _, findings, _ = audit_text(text)
        self.assertNotIn("outside-settlement-period",
                         codes(findings))

    def test_currency_mixing(self):
        rows = [sale(), fee(currency="EUR")]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertIn("currency-mixing", codes(findings))

    def test_single_currency_clean(self):
        _, _, findings, _ = audit_text(make_text([sale(), fee()]))
        self.assertNotIn("currency-mixing", codes(findings))

    def test_currency_case_folded(self):
        rows = [sale(), fee(currency="usd")]
        _, _, findings, _ = audit_text(make_text(rows))
        self.assertNotIn("currency-mixing", codes(findings))


class SummaryTests(unittest.TestCase):
    def test_health_clean_100(self):
        _, _, _, summary = audit_text(make_text([sale(), fee()]))
        self.assertEqual(summary["health_score"], 100)

    def test_health_formula(self):
        _, _, _, summary = audit_text(
            make_text([sale(order="")]))
        # One error over one line: 100 - 100 = 0.
        self.assertEqual(summary["health_score"], 0)

    def test_money_totals(self):
        rows = [sale(), fee(), refund(amount="-40.00")]
        _, _, _, summary = audit_text(make_text(rows))
        self.assertEqual(summary["gross_sales"], "100.00")
        self.assertEqual(summary["refunds"], "40.00")
        self.assertEqual(summary["fees"], "15.00")
        self.assertEqual(summary["net_total"], "45.00")

    def test_refund_and_fee_rates(self):
        rows = [sale(), fee(), refund(amount="-40.00")]
        _, _, _, summary = audit_text(make_text(rows))
        self.assertEqual(summary["refund_rate_percent"], 40.0)
        self.assertEqual(summary["fee_rate_percent"], 15.0)

    def test_fee_totals_ranked(self):
        rows = [sale(amount="200.00"), fee(amount="-30.00"),
                fee(amount="-6.00",
                    description="FBAPerUnitFulfillmentFee"),
                fee(amount="-10.00", description="ShippingFee")]
        _, _, _, summary = audit_text(make_text(rows))
        totals = summary["fee_totals_by_description"]
        self.assertEqual([entry["description"] for entry in totals],
                         ["Commission", "ShippingFee",
                          "FBAPerUnitFulfillmentFee"])
        self.assertEqual(totals[0]["total"], "-30.00")

    def test_top_skus_by_sales(self):
        rows = [sale(amount="50.00"),
                sale(order="ORD-2", amount="80.00", sku="SKU-B")]
        _, _, _, summary = audit_text(make_text(rows))
        self.assertEqual(summary["top_skus_by_sales"][0]["sku"],
                         "SKU-B")

    def test_per_sku_includes_only_sold_principal_units(self):
        rows = [sale(qty="2"), sale(order="ORD-2", qty="3"),
                sale(qty="4", amount="bad"), sale(qty="5", amount="0"),
                sale(qty="6", amount="-1.00"), refund(qty="1"),
                fee(**{"quantity-purchased": "7"})]
        _, _, _, summary = audit_text(make_text(rows))
        self.assertEqual(summary["per_sku"][0]["units"], 5)

    def test_per_sku_without_sales_and_tied_net(self):
        rows = [fee(sku="SKU-B"), refund(sku="SKU-A", amount="-15.00"),
                fee(sku="", amount="-1.00")]
        _, _, findings, summary = audit_text(make_text(rows))
        entries = summary["per_sku"]
        self.assertEqual([e["sku"] for e in entries], ["SKU-A", "SKU-B"])
        self.assertEqual(summary["top_skus_by_sales"], [])
        for entry in entries:
            self.assertEqual(entry["units"], 0)
            self.assertIsNone(entry["fee_rate_percent"])
        text = doctor.render_text(summary, findings,
                                  doctor.default_opts(), AS_OF)
        self.assertIn("SKU-A 0 0.00 0.00 15.00 -15.00 -",
                      " ".join(text.split()))

    def test_sku_column_with_no_values(self):
        for rows in ([], [sale(sku="")]):
            with self.subTest(rows=rows):
                _, _, _, summary = audit_text(make_text(rows))
                self.assertEqual(summary["per_sku"], [])

    def test_counts(self):
        rows = [sale(), fee(), refund(amount="-10.00")]
        _, _, _, summary = audit_text(make_text(rows))
        self.assertEqual(summary["lines"], 3)
        self.assertEqual(summary["orders"], 1)
        self.assertEqual(summary["skus"], 1)
        self.assertEqual(summary["settlements"], 1)

    def test_per_order_risk(self):
        rows = [sale(order="ORD-9", qty="0")]
        _, _, _, summary = audit_text(make_text(rows))
        entry = summary["per_order"][0]
        self.assertEqual(entry["warnings"], 1)
        self.assertEqual(entry["score"], 3)
        self.assertEqual(entry["risk"], "LOW")

    def test_findings_by_code(self):
        _, _, _, summary = audit_text(
            make_text([sale(order="")]))
        self.assertEqual(
            summary["findings_by_code"]["missing-order-id"], 1)

    def test_risk_levels(self):
        self.assertEqual(doctor.risk_level(20), "HIGH")
        self.assertEqual(doctor.risk_level(6), "MEDIUM")
        self.assertEqual(doctor.risk_level(5), "LOW")


class RenderAndCliTests(unittest.TestCase):
    def write_temp(self, text, suffix=".csv"):
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=suffix, delete=False)
        handle.write(text)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return handle.name

    def test_cli_clean_exit_0(self):
        path = self.write_temp(make_text([sale(), fee()]))
        code, out, _ = run_cli([path, "--as-of", "2026-12-19"])
        self.assertEqual(code, 0)
        self.assertIn("Health score: 100/100", out)

    def test_cli_error_exit_1(self):
        path = self.write_temp(make_text([sale(order="")]))
        code, _, _ = run_cli([path, "--as-of", "2026-12-19"])
        self.assertEqual(code, 1)

    def test_cli_warning_exit_0_default(self):
        path = self.write_temp(make_text([sale(order="ORD-2", amount="200.00"), refund()]))
        code, _, _ = run_cli([path, "--as-of", "2026-12-19"])
        self.assertEqual(code, 0)

    def test_cli_strict_warning_exit_1(self):
        path = self.write_temp(make_text([sale(order="ORD-2", amount="200.00"), refund()]))
        code, _, _ = run_cli(
            [path, "--as-of", "2026-12-19", "--strict"])
        self.assertEqual(code, 1)

    def test_cli_check_flag(self):
        path = self.write_temp(make_text([sale(order="")]))
        code, _, _ = run_cli(
            [path, "--as-of", "2026-12-19", "--check"])
        self.assertEqual(code, 1)

    def test_cli_fail_on_never(self):
        path = self.write_temp(make_text([sale(order="")]))
        code, _, _ = run_cli(
            [path, "--as-of", "2026-12-19",
             "--fail-on", "never"])
        self.assertEqual(code, 0)

    def test_cli_fail_on_warning(self):
        path = self.write_temp(make_text([sale(order="ORD-2", amount="200.00"), refund()]))
        code, _, _ = run_cli(
            [path, "--as-of", "2026-12-19",
             "--fail-on", "warning"])
        self.assertEqual(code, 1)

    def test_cli_missing_file_exit_2(self):
        code, _, err = run_cli(["/no/such/file.csv"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)

    def test_cli_bad_as_of_exit_2(self):
        path = self.write_temp(make_text([sale()]))
        code, _, _ = run_cli([path, "--as-of", "whenever"])
        self.assertEqual(code, 2)

    def test_cli_negative_tolerance_exit_2(self):
        path = self.write_temp(make_text([sale()]))
        code, _, _ = run_cli([path, "--tolerance", "-1"])
        self.assertEqual(code, 2)

    def test_cli_json(self):
        path = self.write_temp(make_text([sale(), fee()]))
        code, out, _ = run_cli(
            [path, "--as-of", "2026-12-19", "--json"])
        report = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(report["tool"],
                         "amazon-settlement-doctor")
        self.assertEqual(report["summary"]["net_total"], "85.00")

    def test_per_sku_reports_lowest_net_first(self):
        rows = [sale(qty="2"), fee(), refund(amount="-30.00"),
                fee(amount="3.00", **{"transaction-type": "Refund"}),
                sale(amount="4.25", **{"amount-description": "Shipping"}),
                sale(order="ORD-2", sku="SKU-B", amount="20.00"),
                fee(order="ORD-2", sku="SKU-B", amount="-2.50"),
                refund(order="ORD-2", sku="SKU-B", amount="-20.00")]
        path = self.write_temp(make_text(rows))
        args = [path, "--as-of", "2026-12-19"]
        code, out, _ = run_cli(args + ["--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["summary"]["per_sku"], [
            {"sku": "SKU-B", "units": 1, "gross_sales": "20.00",
             "fees": "2.50", "refunds": "20.00", "net": "-2.50",
             "fee_rate_percent": 12.5},
            {"sku": "SKU-A", "units": 2, "gross_sales": "100.00",
             "fees": "12.00", "refunds": "30.00", "net": "62.25",
             "fee_rate_percent": 12.0},
        ])
        code, out, _ = run_cli(args)
        self.assertEqual(code, 0)
        table = out.split("Per-SKU totals (lowest net first):\n")[1]
        self.assertEqual([line.split() for line in table.splitlines()[1:3]], [
            ["SKU-B", "1", "20.00", "2.50", "20.00", "-2.50", "12.5%"],
            ["SKU-A", "2", "100.00", "12.00", "30.00", "62.25", "12.0%"],
        ])

    def test_no_sku_column_omits_breakdown(self):
        headers = [header for header in HEADERS if header != "sku"]
        path = self.write_temp(make_text([sale(), fee()], headers=headers))
        args = [path, "--as-of", "2026-12-19"]
        code, out, _ = run_cli(args + ["--json"])
        self.assertEqual(code, 0)
        summary = json.loads(out)["summary"]
        self.assertNotIn("per_sku", summary)
        self.assertEqual(summary["top_skus_by_sales"], [])
        self.assertEqual(summary["net_total"], "85.00")
        code, out, _ = run_cli(args)
        self.assertEqual(code, 0)
        self.assertNotIn("Per-SKU", out)

    def test_cli_format_csv(self):
        path = self.write_temp(make_text([sale(order="")]))
        code, out, _ = run_cli(
            [path, "--as-of", "2026-12-19",
             "--format", "csv"])
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("subject,code,severity"))
        self.assertIn("missing-order-id", out)

    def test_cli_out_file(self):
        path = self.write_temp(make_text([sale()]))
        out_path = path + ".out"
        self.addCleanup(
            lambda: os.path.exists(out_path)
            and os.unlink(out_path))
        code, out, _ = run_cli(
            [path, "--as-of", "2026-12-19", "--out", out_path])
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        with open(out_path) as handle:
            self.assertIn("amazon-settlement-doctor",
                          handle.read())

    def test_render_text_sections(self):
        _, _, findings, summary = audit_text(
            make_text([sale(), fee()]))
        text = doctor.render_text(summary, findings,
                                  doctor.default_opts(), AS_OF)
        self.assertIn("Fee totals by description", text)
        self.assertIn("Per-settlement table:", text)
        self.assertIn("Per-order health table", text)
        self.assertIn("No findings.", text)

    def test_max_examples_truncates(self):
        rows = [sale(order="ORD-%d" % i, qty="0")
                for i in range(8)]
        _, _, findings, summary = audit_text(make_text(rows))
        opts = doctor.default_opts()
        opts["max_examples"] = 2
        text = doctor.render_text(summary, findings, opts, AS_OF)
        self.assertIn("and 6 more", text)

    def test_verbose_shows_all(self):
        rows = [sale(order="ORD-%d" % i, qty="0")
                for i in range(8)]
        _, _, findings, summary = audit_text(make_text(rows))
        opts = doctor.default_opts()
        opts["verbose"] = True
        text = doctor.render_text(summary, findings, opts, AS_OF)
        self.assertNotIn("more (use --verbose)", text)


class SampleTests(unittest.TestCase):
    def run_sample(self, name, extra=()):
        path = os.path.join(SAMPLES, name)
        return run_cli([path, "--as-of", "2026-12-19"] + list(extra))

    def test_clean_sample(self):
        code, out, _ = self.run_sample("clean.csv")
        self.assertEqual(code, 0)
        self.assertIn("Lines: 12", out)
        self.assertIn("Health score: 99/100", out)
        self.assertIn("Errors: 0  Warnings: 1", out)
        self.assertIn("negative-order-net x1", out)
        self.assertIn("111-0000003-0000003: sale principal of 20.00 "
                      "leaves a net of -0.60 for this order", out)

    def test_warnings_only_sample(self):
        code, out, _ = self.run_sample("warnings-only.csv")
        self.assertEqual(code, 0)
        self.assertIn("Lines: 12", out)
        self.assertIn("Errors: 0  Warnings: 6", out)
        self.assertIn("Health score: 90/100", out)

    def test_warnings_only_strict(self):
        code, _, _ = self.run_sample("warnings-only.csv",
                                     ["--strict"])
        self.assertEqual(code, 1)

    def test_messy_sample(self):
        code, out, _ = self.run_sample("sample.tsv")
        self.assertEqual(code, 1)
        self.assertIn("Lines: 20", out)
        self.assertIn("Errors: 10  Warnings: 8", out)
        self.assertIn("Health score: 42/100", out)

    def test_messy_sample_codes(self):
        path = os.path.join(SAMPLES, "sample.tsv")
        code, out, _ = run_cli(
            [path, "--as-of", "2026-12-19", "--json"])
        report = json.loads(out)
        found = {finding["code"] for finding in report["findings"]}
        for expected in (
                "settlement-total-mismatch", "duplicate-line",
                "refund-exceeds-sale", "refund-no-sale",
                "negative-order-net",
                "fee-rate-outlier", "reserve-hold",
                "zero-quantity-amount", "future-posted-date",
                "outside-settlement-period", "currency-mixing",
                "repeated-adjustment-leak",
                "chargeback-no-order", "missing-order-id",
                "malformed-row", "invalid-amount",
                "invalid-date", "sign-anomaly"):
            self.assertIn(expected, found)


if __name__ == "__main__":
    unittest.main()
