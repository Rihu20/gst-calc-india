from datetime import date
from decimal import Decimal as Dec

import pytest

from gst_calc_india import GSTError, LineItem, calculate_gst, calculate_invoice, determine_supply, resolve_state, states


# ------------------------------------------------------- state abbreviations
@pytest.mark.parametrize(
    "abbr,code",
    [("DL", "07"), ("up", "09"), ("MH", "27"), ("ka", "29"), ("TN", "33"), ("OR", "21"), ("OD", "21"),
     ("TS", "36"), ("TG", "36"), ("UK", "05"), ("UT", "05"), ("AP", "37"), ("CH", "04"), ("LA", "38"),
     (" wb ", "19"), ("CG", "22"), ("CT", "22")],
)
def test_resolve_state_abbreviations(abbr, code):
    assert resolve_state(abbr) == code


def test_every_state_has_alpha_field_and_alphas_are_unique():
    seen = {}
    for code, info in states().items():
        assert "alpha" in info and "alternates" in info, code
        for a in [info["alpha"], *info["alternates"]]:
            if a:
                assert a not in seen, f"{a} used by {seen.get(a)} and {code}"
                seen[a] = code


def test_unknown_abbreviation():
    with pytest.raises(GSTError):
        resolve_state("XX")


def test_abbreviations_in_calculation():
    assert calculate_gst(1000, 18, "mh", "KA").igst == Dec("180.00")
    assert calculate_gst(1000, 18, "DL", "dl").cgst == Dec("90.00")


# ---------------------------------------------------------------- SEZ direction
def test_supply_to_sez_default_zero_rated():
    ctx = determine_supply("27", "27", sez=True)
    assert ctx.sez_direction == "to" and ctx.zero_rated and ctx.supply_type == "INTER"
    assert calculate_gst(1000, 18, "27", "27", sez=True, lut=True).total_tax == 0
    assert any("zero-rated (Sec 16)" in e for e in ctx.explanation)


def test_supply_by_sez_to_dta_charges_igst_and_ignores_lut():
    r = calculate_gst(1000, 18, "27", "27", sez=True, lut=True, sez_direction="by")
    assert r.igst == Dec("180.00") and r.cgst == 0
    text = " ".join(r.explanation)
    assert "NOT zero-rated" in text and "LUT/bond ignored" in text
    assert "Zero-rated" not in text


def test_supply_by_sez_without_lut():
    ctx = determine_supply("27", "29", sez=True, sez_direction="by")
    assert not ctx.zero_rated and ctx.supply_type == "INTER"
    assert not any("Zero-rated" in e for e in ctx.explanation)


def test_sez_direction_on_invoice():
    inv = calculate_invoice([LineItem("x", unit_price=500, rate=18)], "29", "29", sez=True, lut=True,
                            sez_direction="by")
    assert inv.igst == Dec("90.00")


def test_bad_sez_direction():
    with pytest.raises(GSTError):
        determine_supply("27", "27", sez=True, sez_direction="from")


def test_export_unaffected_by_sez_direction():
    assert calculate_gst(1000, 18, "27", "96", export=True, lut=True, sez_direction="by").total_tax == 0


# ------------------------------------------------------------ GST 2.0 warning
@pytest.mark.parametrize("rate", [12, 28])
def test_warning_for_removed_slab_on_or_after_gst2(rate):
    on = calculate_gst(1000, rate, "27", "27", invoice_date="2025-09-22")
    assert on.warnings and "GST 2.0" in on.warnings[0]
    later = calculate_invoice([LineItem(unit_price=100, rate=rate)], "27", "29", invoice_date=date(2026, 1, 5))
    assert later.warnings


@pytest.mark.parametrize("kwargs", [{"invoice_date": "2025-09-21"}, {}, {"invoice_date": "21-09-2025"}])
def test_no_warning_before_gst2_or_without_date(kwargs):
    assert calculate_gst(1000, 12, "27", "27", **kwargs).warnings == []


def test_no_warning_for_current_slabs_or_exempt_lines():
    assert calculate_gst(1000, 18, "27", "27", invoice_date="2025-10-01").warnings == []
    inv = calculate_invoice([LineItem(unit_price=100, rate=12, category="exempt")], "27", "27",
                            invoice_date="2025-10-01")
    assert inv.warnings == []


def test_bad_invoice_date():
    with pytest.raises(GSTError):
        calculate_gst(1000, 18, "27", "27", invoice_date="Sept 22")


def test_gst2_date_lives_in_config():
    from gst_calc_india import config

    assert config()["gst_2_0"]["effective_from"] == "2025-09-22"
    assert config()["gst_2_0"]["removed_rates"] == [12, 28]
