from decimal import Decimal as Dec

import pytest

from gst_calc_india import (
    GSTError,
    LineItem,
    calculate_gst,
    calculate_invoice,
    determine_supply,
    resolve_state,
    uses_utgst,
)

MH = "27"
KA = "29"


# ------------------------------------------------------------ supply type
def test_intra_state_cgst_sgst():
    r = calculate_gst(1000, 18, MH, MH)
    assert r.supply_type == "INTRA"
    assert (r.cgst, r.sgst, r.igst) == (Dec("90.00"), Dec("90.00"), Dec("0"))
    assert r.total == Dec("1180.00")
    assert any("intra-state" in e for e in r.explanation)


def test_inter_state_igst():
    r = calculate_gst(1000, 18, MH, KA)
    assert r.supply_type == "INTER"
    assert r.igst == Dec("180.00") and r.cgst == 0
    assert any("IGST" in e for e in r.explanation)


@pytest.mark.parametrize("ut", ["04", "26", "31", "35", "38"])
def test_utgst_for_ut_without_legislature(ut):
    r = calculate_gst(100, 18, ut, ut)
    assert r.utgst == Dec("9.00") and r.sgst == 0 and r.cgst == Dec("9.00")
    assert any("UTGST" in e for e in r.explanation)


@pytest.mark.parametrize("code", ["07", "34", "01"])
def test_delhi_puducherry_jk_use_sgst(code):
    assert not uses_utgst(code)
    r = calculate_gst(100, 5, code, code)
    assert r.sgst == Dec("2.50") and r.utgst == 0


def test_sez_is_inter_state_even_in_same_state():
    ctx = determine_supply(MH, MH, sez=True)
    assert ctx.supply_type == "INTER"
    r = calculate_gst(1000, 18, MH, MH, sez=True)
    assert r.igst == Dec("180.00")


def test_sez_under_lut_no_tax():
    r = calculate_gst(1000, 18, MH, MH, sez=True, lut=True)
    assert r.total_tax == 0 and r.total == Dec("1000.00")
    assert any("LUT" in e for e in r.explanation)


def test_export_with_payment_and_lut():
    paid = calculate_gst(1000, 18, MH, "96", export=True)
    assert paid.igst == Dec("180.00")
    lut = calculate_gst(1000, 18, MH, "", export=True, lut=True)
    assert lut.total_tax == 0


def test_resolve_state_variants():
    assert resolve_state(27) == "27"
    assert resolve_state("7") == "07"
    assert resolve_state("Karnataka") == "29"
    assert resolve_state("karnataka") == "29"
    assert resolve_state("27AAPFU0939F1ZV") == "27"
    with pytest.raises(GSTError):
        resolve_state("Atlantis")
    with pytest.raises(GSTError):
        resolve_state("55")


def test_gstins_as_states():
    r = calculate_gst(100, 18, "27AAPFU0939F1ZV", "29AAPFU0939F1ZR")
    assert r.supply_type == "INTER"


# ---------------------------------------------------------- inclusive / cess
def test_tax_inclusive_back_calculation():
    r = calculate_gst(1180, 18, MH, MH, inclusive=True)
    assert r.taxable_value == Dec("1000.00")
    assert r.cgst == Dec("90.00")
    assert r.total == Dec("1180.00")


def test_tax_inclusive_odd_amount_paisa_difference_is_visible():
    r = calculate_gst(100, 18, MH, MH, inclusive=True)
    assert r.taxable_value == Dec("84.75")
    assert r.cgst == Dec("7.63")
    # 84.75 + 7.63 + 7.63 = 100.01: a known 1-paisa effect of line-level rounding
    assert r.total == Dec("100.01")


def test_ad_valorem_cess():
    r = calculate_gst(1000, 28, MH, KA, cess_rate=12)
    assert r.igst == Dec("280.00") and r.cess == Dec("120.00")
    assert r.total == Dec("1400.00")


def test_specific_cess_per_unit():
    inv = calculate_invoice(
        [LineItem("Cigarettes", quantity=10, unit_price=100, rate=28, cess_rate=5, cess_per_unit=2)],
        MH, MH,
    )
    ln = inv.lines[0]
    assert ln.taxable_value == Dec("1000.00")
    assert ln.cess == Dec("70.00")  # 5% of 1000 + 10 x 2
    assert ln.cgst == Dec("140.00")


def test_inclusive_with_cess():
    r = calculate_gst(1400, 28, MH, KA, inclusive=True, cess_rate=12)
    assert r.taxable_value == Dec("1000.00")


# -------------------------------------------------------- categories / RCM
@pytest.mark.parametrize("cat", ["exempt", "nil", "non_gst"])
def test_no_tax_categories(cat):
    inv = calculate_invoice([LineItem("x", unit_price=500, rate=18, category=cat)], MH, KA)
    assert inv.total_tax == 0
    assert inv.invoice_value == Dec("500")


def test_zero_rated_category():
    inv = calculate_invoice([LineItem("x", unit_price=500, rate=18, category="zero_rated")], MH, "96", export=True)
    assert inv.total_tax == 0


def test_unknown_category():
    with pytest.raises(GSTError):
        calculate_invoice([LineItem(unit_price=1, category="weird")], MH, MH)


def test_reverse_charge_not_collected():
    inv = calculate_invoice([LineItem("Legal fees", unit_price=10000, rate=18)], MH, MH, reverse_charge=True)
    assert inv.cgst == Dec("900.00")
    assert inv.amount_collectable == Dec("10000")
    assert inv.invoice_value == Dec("11800.00")
    assert any("Reverse charge" in e for e in inv.explanation)


# ---------------------------------------------------------------- invoices
def test_multi_line_invoice_with_discounts_and_rounding():
    inv = calculate_invoice(
        [
            LineItem("Widget", quantity=3, unit_price="333.33", rate=18, hsn="8471", discount_percent=10),
            {"description": "Service", "unit_price": 1000, "rate": 5, "discount": 50},
            LineItem("Book", unit_price=250, rate=0, category="exempt"),
        ],
        MH, MH,
    )
    w, s, b = inv.lines
    assert w.gross == Dec("999.99") and w.discount == Dec("100.00") and w.taxable_value == Dec("899.99")
    assert w.cgst == Dec("81.00")  # 899.99 * 9% = 80.9991
    assert s.taxable_value == Dec("950.00") and s.cgst == Dec("23.75")
    assert b.total_tax == 0
    assert inv.taxable_value == Dec("2099.99")
    assert inv.value_before_rounding == Dec("2099.99") + 2 * Dec("81.00") + 2 * Dec("23.75")
    assert inv.value_before_rounding == Dec("2309.49")
    assert inv.invoice_value == Dec("2309")
    assert inv.round_off == Dec("-0.49")
    keys = {r["rate_key"] for r in inv.rate_summary}
    assert keys == {"taxable@18", "taxable@5", "exempt@0"}


def test_invoice_discount_pro_rata():
    inv = calculate_invoice(
        [LineItem("A", unit_price=600, rate=18), LineItem("B", unit_price=400, rate=5)],
        MH, KA, invoice_discount=100,
    )
    assert inv.lines[0].taxable_value == Dec("540.00")
    assert inv.lines[1].taxable_value == Dec("360.00")
    assert inv.taxable_value == Dec("900.00")


def test_invoice_discount_remainder_goes_to_last_line():
    inv = calculate_invoice(
        [LineItem("A", unit_price=100, rate=18)] * 3, MH, MH, invoice_discount=10,
    )
    assert sum(ln.discount for ln in inv.lines) == Dec("10.00")
    assert inv.taxable_value == Dec("290.00")


@pytest.mark.parametrize("mode,expected", [("nearest", "1181"), ("up", "1181"), ("down", "1180"), ("none", "1180.50")])
def test_rounding_modes(mode, expected):
    inv = calculate_invoice([LineItem(unit_price="1000.42", rate=18)], MH, KA, rounding=mode)
    # 1000.42 + 180.08 = 1180.50
    assert inv.invoice_value == Dec(expected)


def test_to_dict_is_json_ready():
    import json

    inv = calculate_invoice([LineItem("A", unit_price=100, rate=18)], MH, MH)
    text = json.dumps(inv.to_dict())
    assert '"supply_type": "INTRA"' in text


def test_warning_for_unusual_rate():
    inv = calculate_invoice([LineItem("A", unit_price=100, rate=17)], MH, MH)
    assert inv.warnings and "17" in inv.warnings[0]


# ------------------------------------------------------------- bad input
@pytest.mark.parametrize(
    "kwargs",
    [
        {"unit_price": -1, "rate": 18},
        {"unit_price": 100, "rate": -5},
        {"unit_price": 100, "rate": 150},
        {"unit_price": 100, "rate": 18, "discount": 200},
        {"quantity": -2, "unit_price": 100, "rate": 18},
        {"unit_price": "abc", "rate": 18},
    ],
)
def test_invalid_lines(kwargs):
    with pytest.raises(GSTError):
        calculate_invoice([LineItem(**kwargs)], MH, MH)


def test_empty_invoice_and_bad_discount():
    with pytest.raises(GSTError):
        calculate_invoice([], MH, MH)
    with pytest.raises(GSTError):
        calculate_invoice([LineItem(unit_price=10, rate=5)], MH, MH, invoice_discount=50)
    with pytest.raises(GSTError):
        calculate_invoice([LineItem(unit_price=10, rate=5)], MH, MH, invoice_discount=-1)
    with pytest.raises(GSTError):
        calculate_invoice([LineItem(unit_price=10, rate=5)], MH, MH, rounding="banker")


def test_float_inputs_are_exact():
    r = calculate_gst(0.1 + 0.2, 18, MH, KA)  # 0.30000000000000004
    assert r.taxable_value == Dec("0.30")
