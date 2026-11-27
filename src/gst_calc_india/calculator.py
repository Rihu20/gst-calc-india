"""GST calculation: CGST+SGST/UTGST vs IGST, cess, reverse charge, invoices.

Every amount is a :class:`decimal.Decimal`. Inputs may be ``int``, ``float``,
``str`` or ``Decimal``.

Quick start:
    >>> from gst_calc_india import calculate_gst
    >>> r = calculate_gst(1000, 18, supplier_state="27", place_of_supply="27")
    >>> str(r.cgst), str(r.sgst), str(r.total)
    ('90.00', '90.00', '1180.00')
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from functools import lru_cache
from importlib import resources
from typing import Any, Dict, List, Optional, Sequence, Union

Number = Union[int, float, str, Decimal]
ZERO = Decimal("0")
HUNDRED = Decimal("100")

#: Supply categories accepted on a line item.
CATEGORIES = ("taxable", "exempt", "nil", "non_gst", "zero_rated")


class GSTError(ValueError):
    """Raised for invalid input (unknown state, negative quantity, ...)."""


# ------------------------------------------------------------------ data
@lru_cache(maxsize=None)
def _load(name: str) -> Dict[str, Any]:
    text = resources.files("gst_calc_india").joinpath("data").joinpath(name).read_text(encoding="utf-8")
    return json.loads(text)


def config() -> Dict[str, Any]:
    """The bundled ``gst_config.json`` (rates, UTGST codes, rounding)."""
    return _load("gst_config.json")


def states() -> Dict[str, Dict[str, Any]]:
    """GST state code -> {name, type, legislature}."""
    return _load("state_codes.json")["codes"]


def D(value: Number) -> Decimal:
    """Convert to Decimal safely (floats go through ``repr``)."""
    if isinstance(value, bool):
        raise GSTError("Booleans are not numbers")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        return Decimal(repr(value))
    try:
        return Decimal(str(value).replace(",", "").strip())
    except Exception:
        raise GSTError(f"Not a number: {value!r}") from None


def money(value: Decimal, places: Optional[int] = None) -> Decimal:
    """Round half-up to ``places`` (default: config ``tax_decimals``)."""
    p = config()["rounding"]["tax_decimals"] if places is None else places
    return value.quantize(Decimal(1).scaleb(-p), rounding=ROUND_HALF_UP)


def resolve_state(value: Union[str, int]) -> str:
    """Return a 2-digit state code from a code (``27``/``"7"``), a GSTIN, a state name
    or a 2-letter abbreviation (``"MH"``, ``"dl"``, ``"OR"``/``"OD"``, ``"TS"``/``"TG"``).

    Raises:
        GSTError: if the state cannot be identified.
    """
    text = str(value).strip()
    codes = states()
    if text.isdigit():
        code = text.zfill(2)
        if code in codes:
            return code
    if len(text) == 15 and text[:2].isdigit() and text[:2] in codes:
        return text[:2]  # looks like a GSTIN
    upper = text.upper()
    if len(upper) == 2 and upper.isalpha():
        for code, info in codes.items():
            if upper == info.get("alpha") or upper in info.get("alternates", []):
                return code
    lowered = text.lower()
    for code, info in codes.items():
        if info["name"].lower() == lowered:
            return code
    raise GSTError(f"Unknown state / place of supply: {value!r}")


def state_label(code: str) -> str:
    return f"{code} ({states()[code]['name']})"


def uses_utgst(code: str) -> bool:
    """True when the state code is a UT without legislature (UTGST instead of SGST)."""
    return code in config()["utgst_codes"]


# ---------------------------------------------------------------- supply type
@dataclass
class SupplyContext:
    """Where and how the supply happens (shared by all lines of an invoice)."""

    supplier_state: str
    place_of_supply: str
    supply_type: str  # "INTRA" or "INTER"
    local_head: str  # "SGST" or "UTGST" (only meaningful for INTRA)
    sez: bool = False
    export: bool = False
    lut: bool = False
    reverse_charge: bool = False
    sez_direction: str = "to"
    invoice_date: Optional[date] = None
    explanation: List[str] = field(default_factory=list)

    @property
    def zero_rated(self) -> bool:
        """Exports and supplies *to* an SEZ are zero-rated (IGST Act Sec 16).
        Supplies *by* an SEZ to the DTA are not."""
        return self.export or (self.sez and self.sez_direction == "to")


SEZ_DIRECTIONS = ("to", "by")


def determine_supply(
    supplier_state: Union[str, int],
    place_of_supply: Union[str, int],
    sez: bool = False,
    export: bool = False,
    lut: bool = False,
    reverse_charge: bool = False,
    sez_direction: str = "to",
) -> SupplyContext:
    """Decide intra-state (CGST + SGST/UTGST) vs inter-state (IGST).

    Args:
        supplier_state: Code, name, 2-letter abbreviation or supplier GSTIN.
        place_of_supply: Code, name, abbreviation or recipient GSTIN. Use ``96`` for exports.
        sez: The supply involves an SEZ unit/developer - always inter-state.
        export: Export of goods/services - always inter-state, zero-rated.
        lut: Zero-rated supply under LUT/bond, i.e. without payment of IGST.
            Only applies to exports and supplies *to* an SEZ.
        reverse_charge: Tax payable by the recipient.
        sez_direction: ``"to"`` (default) - supply to an SEZ: zero-rated (Sec 16).
            ``"by"`` - supply by an SEZ to the DTA: inter-state (Sec 7(5)(b)) but
            not zero-rated, so IGST is charged and ``lut`` is ignored.
    """
    if sez_direction not in SEZ_DIRECTIONS:
        raise GSTError(f"sez_direction must be one of {SEZ_DIRECTIONS}")
    sup = resolve_state(supplier_state)
    pos = "96" if export and str(place_of_supply).strip() in ("", "96") else resolve_state(place_of_supply)
    ctx = SupplyContext(sup, pos, "INTER", "SGST", sez=sez, export=export, lut=lut,
                        reverse_charge=reverse_charge, sez_direction=sez_direction)
    exp = ctx.explanation
    if export or pos == config()["foreign_country_code"]:
        ctx.export = True
        exp.append("Export is a zero-rated, inter-state supply (IGST Act Sec 7(2)/7(5)(a), Sec 16) -> IGST")
    elif sez and sez_direction == "to":
        exp.append("Supply to an SEZ unit/developer is an inter-state (IGST Act Sec 7(5)(b)), "
                   "zero-rated (Sec 16) supply -> IGST")
    elif sez:
        exp.append("Supply by an SEZ unit to the DTA is treated as inter-state (IGST Act Sec 7(5)(b)) "
                   "but is NOT zero-rated -> IGST charged at the normal rate")
        if lut:
            exp.append("LUT/bond ignored: it only applies to zero-rated supplies")
            ctx.lut = False
    elif sup == pos:
        ctx.supply_type = "INTRA"
        ctx.local_head = "UTGST" if uses_utgst(pos) else "SGST"
        exp.append(
            f"Supplier state {state_label(sup)} = place of supply {state_label(pos)} -> "
            f"intra-state supply: CGST + {ctx.local_head}"
        )
        if ctx.local_head == "UTGST":
            exp.append(f"{states()[pos]['name']} is a Union Territory without legislature -> UTGST instead of SGST")
    else:
        exp.append(
            f"Supplier state {state_label(sup)} != place of supply {state_label(pos)} -> "
            "inter-state supply: IGST"
        )
    if ctx.zero_rated and lut:
        exp.append("Zero-rated under LUT/bond -> no IGST charged (refund of unutilised ITC available)")
    elif ctx.zero_rated:
        exp.append("Zero-rated with payment of IGST -> IGST charged (refund of IGST paid can be claimed)")
    if reverse_charge:
        exp.append("Reverse charge: tax is payable by the recipient and is NOT collected in the invoice total")
    return ctx


# ------------------------------------------------------------------- lines
@dataclass
class LineItem:
    """One invoice line.

    Attributes:
        description: Free text.
        quantity: Units (default 1).
        unit_price: Price per unit. Tax-inclusive when ``price_includes_tax``.
        rate: GST rate in percent (e.g. 18).
        hsn: HSN/SAC code (informational).
        discount: Flat discount amount on the line (before tax).
        discount_percent: Percentage discount on the line (before tax).
        cess_rate: Ad-valorem compensation cess percent.
        cess_per_unit: Specific cess per unit (e.g. Rs/1000 sticks).
        price_includes_tax: ``unit_price`` already includes GST + cess.
        category: ``taxable`` | ``exempt`` | ``nil`` | ``non_gst`` | ``zero_rated``.
    """

    description: str = ""
    quantity: Number = 1
    unit_price: Number = 0
    rate: Number = 0
    hsn: str = ""
    discount: Number = 0
    discount_percent: Number = 0
    cess_rate: Number = 0
    cess_per_unit: Number = 0
    price_includes_tax: bool = False
    category: str = "taxable"


@dataclass
class LineResult:
    """Computed amounts for one line."""

    description: str
    hsn: str
    category: str
    quantity: Decimal
    rate: Decimal
    gross: Decimal
    discount: Decimal
    taxable_value: Decimal
    cgst: Decimal = ZERO
    sgst: Decimal = ZERO
    utgst: Decimal = ZERO
    igst: Decimal = ZERO
    cess: Decimal = ZERO
    explanation: List[str] = field(default_factory=list)

    @property
    def total_tax(self) -> Decimal:
        return self.cgst + self.sgst + self.utgst + self.igst + self.cess

    @property
    def line_total(self) -> Decimal:
        return self.taxable_value + self.total_tax


def _tax_line(item: LineItem, ctx: SupplyContext, extra_discount: Decimal = ZERO) -> LineResult:
    qty, price, rate = D(item.quantity), D(item.unit_price), D(item.rate)
    cess_rate, cess_unit = D(item.cess_rate), D(item.cess_per_unit)
    category = item.category.lower()
    if category not in CATEGORIES:
        raise GSTError(f"Unknown category {item.category!r}; use one of {CATEGORIES}")
    for name, val in (("quantity", qty), ("unit_price", price), ("rate", rate),
                      ("cess_rate", cess_rate), ("cess_per_unit", cess_unit)):
        if val < 0:
            raise GSTError(f"{name} cannot be negative (use a credit note for returns)")
    if rate > 100:
        raise GSTError("rate looks wrong (> 100%)")

    explanation: List[str] = []
    no_tax = category in ("exempt", "nil", "non_gst")
    lut_zero = category == "zero_rated" or (ctx.zero_rated and ctx.lut)
    if no_tax:
        explanation.append(f"{category.replace('_', '-')} supply -> no GST charged")
    effective_rate = ZERO if (no_tax or lut_zero) else rate
    effective_cess = ZERO if (no_tax or lut_zero) else cess_rate
    effective_cess_unit = ZERO if (no_tax or lut_zero) else cess_unit

    gross = qty * price
    discount = D(item.discount) + gross * D(item.discount_percent) / HUNDRED + extra_discount
    net = gross - discount
    if net < 0:
        raise GSTError(f"Discount exceeds line value for {item.description!r}")

    if item.price_includes_tax and (effective_rate or effective_cess or effective_cess_unit):
        # net = taxable * (1 + rate% + cess%) + qty * cess_per_unit
        divisor = 1 + (effective_rate + effective_cess) / HUNDRED
        taxable = money((net - qty * effective_cess_unit) / divisor)
        explanation.append(
            f"Price includes tax: taxable value = ({net} - specific cess) / {divisor.normalize()} = {taxable}"
        )
    else:
        taxable = money(net)

    res = LineResult(item.description, item.hsn, category, qty, rate, money(gross),
                     money(discount), taxable, explanation=explanation)
    if effective_rate:
        if ctx.supply_type == "INTRA":
            half = money(taxable * effective_rate / 2 / HUNDRED)
            res.cgst = half
            if ctx.local_head == "UTGST":
                res.utgst = half
            else:
                res.sgst = half
            explanation.append(
                f"CGST {(effective_rate / 2).normalize()}% = {half}; {ctx.local_head} "
                f"{(effective_rate / 2).normalize()}% = {half}"
            )
        else:
            res.igst = money(taxable * effective_rate / HUNDRED)
            explanation.append(f"IGST {effective_rate.normalize()}% on {taxable} = {res.igst}")
    elif lut_zero and rate:
        explanation.append(f"Zero-rated under LUT: GST rate {rate.normalize()}% not charged")
    if effective_cess or effective_cess_unit:
        res.cess = money(taxable * effective_cess / HUNDRED + qty * effective_cess_unit)
        explanation.append(f"Compensation cess = {res.cess}")
    rates = config()["allowed_rates"]
    if category == "taxable" and float(rate) not in [float(r) for r in rates]:
        explanation.append(f"WARNING: {rate}% is not a notified GST rate in gst_config.json")
    g2 = config()["gst_2_0"]
    if (category == "taxable" and ctx.invoice_date is not None
            and ctx.invoice_date >= date.fromisoformat(g2["effective_from"])
            and float(rate) in [float(r) for r in g2["removed_rates"]]):
        explanation.append(
            f"WARNING: {rate.normalize()}% slab was removed for most goods/services from "
            f"{date.fromisoformat(g2['effective_from']):%d-%m-%Y} (GST 2.0); invoice dated "
            f"{ctx.invoice_date:%d-%m-%Y} - check the current rate for this item"
        )
    return res


# ----------------------------------------------------------------- invoices
@dataclass
class InvoiceResult:
    """Full invoice computation."""

    context: SupplyContext
    lines: List[LineResult]
    taxable_value: Decimal
    cgst: Decimal
    sgst: Decimal
    utgst: Decimal
    igst: Decimal
    cess: Decimal
    total_tax: Decimal
    value_before_rounding: Decimal
    round_off: Decimal
    invoice_value: Decimal
    amount_collectable: Decimal
    rate_summary: List[Dict[str, Any]]
    explanation: List[str]
    warnings: List[str]

    @property
    def supply_type(self) -> str:
        return self.context.supply_type

    def to_dict(self) -> Dict[str, Any]:
        """JSON-friendly dict (Decimals become strings)."""

        def conv(v: Any) -> Any:
            if isinstance(v, Decimal):
                return str(v)
            if isinstance(v, list):
                return [conv(x) for x in v]
            if isinstance(v, dict):
                return {k: conv(x) for k, x in v.items()}
            return v

        lines = []
        for ln in self.lines:
            d = {k: conv(v) for k, v in ln.__dict__.items()}
            d["total_tax"] = str(ln.total_tax)
            d["line_total"] = str(ln.line_total)
            lines.append(d)
        return {
            "supply_type": self.supply_type,
            "supplier_state": self.context.supplier_state,
            "place_of_supply": self.context.place_of_supply,
            "reverse_charge": self.context.reverse_charge,
            "lines": lines,
            "taxable_value": str(self.taxable_value),
            "cgst": str(self.cgst),
            "sgst": str(self.sgst),
            "utgst": str(self.utgst),
            "igst": str(self.igst),
            "cess": str(self.cess),
            "total_tax": str(self.total_tax),
            "value_before_rounding": str(self.value_before_rounding),
            "round_off": str(self.round_off),
            "invoice_value": str(self.invoice_value),
            "amount_collectable": str(self.amount_collectable),
            "rate_summary": conv(self.rate_summary),
            "explanation": list(self.explanation),
            "warnings": list(self.warnings),
        }


def _round_total(value: Decimal, mode: str) -> Decimal:
    modes = {"nearest": ROUND_HALF_UP, "up": ROUND_CEILING, "down": ROUND_FLOOR}
    if mode == "none":
        return value
    if mode not in modes:
        raise GSTError("rounding must be nearest | up | down | none")
    return value.quantize(Decimal("1"), rounding=modes[mode])


def calculate_invoice(
    items: Sequence[Union[LineItem, Dict[str, Any]]],
    supplier_state: Union[str, int],
    place_of_supply: Union[str, int],
    sez: bool = False,
    export: bool = False,
    lut: bool = False,
    reverse_charge: bool = False,
    invoice_discount: Number = 0,
    rounding: Optional[str] = None,
    sez_direction: str = "to",
    invoice_date: Optional[Union[date, str]] = None,
) -> InvoiceResult:
    """Compute GST for a whole invoice.

    Args:
        items: ``LineItem`` objects or dicts with the same keys.
        sez_direction: ``"to"`` or ``"by"`` an SEZ (see :func:`determine_supply`).
        invoice_date: Optional; enables the GST 2.0 check that warns when a
            removed slab (12%/28%) is used on or after the date in gst_config.json.
        invoice_discount: Discount on the whole invoice (pre-tax, shown on the
            invoice). It is split across lines in proportion to their value
            after line discounts.
        rounding: Invoice-total rounding: ``nearest`` (default from config),
            ``up``, ``down`` or ``none``.

    Raises:
        GSTError: for invalid input.
    """
    if not items:
        raise GSTError("Invoice needs at least one line item")
    ctx = determine_supply(supplier_state, place_of_supply, sez, export, lut, reverse_charge, sez_direction)
    ctx.invoice_date = _to_date(invoice_date)
    line_items = [i if isinstance(i, LineItem) else LineItem(**i) for i in items]

    inv_disc = D(invoice_discount)
    shares = [ZERO] * len(line_items)
    if inv_disc:
        if inv_disc < 0:
            raise GSTError("invoice_discount cannot be negative")
        bases = []
        for it in line_items:
            gross = D(it.quantity) * D(it.unit_price)
            bases.append(gross - D(it.discount) - gross * D(it.discount_percent) / HUNDRED)
        base_total = sum(bases, ZERO)
        if inv_disc > base_total:
            raise GSTError("invoice_discount exceeds invoice value")
        allocated = ZERO
        for idx, base in enumerate(bases):
            if idx == len(bases) - 1:
                shares[idx] = inv_disc - allocated  # last line takes the paise difference
            else:
                shares[idx] = money(inv_disc * base / base_total) if base_total else ZERO
                allocated += shares[idx]
        ctx.explanation.append(f"Invoice discount {inv_disc} split pro-rata across lines before tax")

    lines = [_tax_line(it, ctx, shares[i]) for i, it in enumerate(line_items)]

    def total(attr: str) -> Decimal:
        return sum((getattr(ln, attr) for ln in lines), ZERO)

    taxable = total("taxable_value")
    cgst, sgst, utgst, igst, cess = (total(a) for a in ("cgst", "sgst", "utgst", "igst", "cess"))
    total_tax = cgst + sgst + utgst + igst + cess
    before = taxable + total_tax
    mode = rounding or config()["rounding"]["invoice_total"]
    collect_base = taxable if reverse_charge else before
    rounded = _round_total(collect_base, mode)
    round_off = rounded - collect_base

    summary: Dict[str, Dict[str, Decimal]] = {}
    for ln in lines:
        key = f"{ln.category}@{ln.rate.normalize()}"
        row = summary.setdefault(key, {"taxable_value": ZERO, "cgst": ZERO, "sgst": ZERO,
                                       "utgst": ZERO, "igst": ZERO, "cess": ZERO})
        for a in row:
            row[a] += getattr(ln, a)
    rate_summary = [{"rate_key": k, **v} for k, v in summary.items()]

    explanation = list(ctx.explanation)
    if round_off:
        explanation.append(f"Invoice total rounded ({mode}): round-off {round_off}")
    warnings = [e for ln in lines for e in ln.explanation if e.startswith("WARNING")]
    return InvoiceResult(
        context=ctx, lines=lines, taxable_value=taxable, cgst=cgst, sgst=sgst, utgst=utgst,
        igst=igst, cess=cess, total_tax=total_tax, value_before_rounding=before,
        round_off=round_off, invoice_value=rounded if not reverse_charge else money(before),
        amount_collectable=rounded, rate_summary=rate_summary, explanation=explanation,
        warnings=warnings,
    )


# ------------------------------------------------------------ quick helper
@dataclass
class QuickResult:
    """Result of :func:`calculate_gst` for a single amount."""

    supply_type: str
    taxable_value: Decimal
    cgst: Decimal
    sgst: Decimal
    utgst: Decimal
    igst: Decimal
    cess: Decimal
    total_tax: Decimal
    total: Decimal
    explanation: List[str]
    warnings: List[str] = field(default_factory=list)


def calculate_gst(
    amount: Number,
    rate: Number,
    supplier_state: Union[str, int],
    place_of_supply: Union[str, int],
    inclusive: bool = False,
    cess_rate: Number = 0,
    reverse_charge: bool = False,
    sez: bool = False,
    export: bool = False,
    lut: bool = False,
    sez_direction: str = "to",
    invoice_date: Optional[Union[date, str]] = None,
) -> QuickResult:
    """GST on one amount. ``inclusive=True`` back-calculates from a tax-inclusive amount.

    The ``total`` is *not* rounded to the rupee (use :func:`calculate_invoice` for that).
    """
    inv = calculate_invoice(
        [LineItem(unit_price=amount, rate=rate, cess_rate=cess_rate, price_includes_tax=inclusive)],
        supplier_state, place_of_supply, sez=sez, export=export, lut=lut,
        reverse_charge=reverse_charge, rounding="none", sez_direction=sez_direction,
        invoice_date=invoice_date,
    )
    ln = inv.lines[0]
    return QuickResult(inv.supply_type, ln.taxable_value, ln.cgst, ln.sgst, ln.utgst, ln.igst,
                       ln.cess, ln.total_tax, ln.line_total, inv.explanation + ln.explanation,
                       list(inv.warnings))


def _to_date(value: Optional[Union[date, str]]) -> Optional[date]:
    if value is None or isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise GSTError(f"invoice_date {value!r} must be YYYY-MM-DD or DD-MM-YYYY")
