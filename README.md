# gst-calc-india

> Correct Indian GST maths in one call — CGST+SGST / UTGST vs IGST from supplier state and place of supply, cess, reverse charge, SEZ/export, discounts, rounding — with a plain-English **explanation** of every decision.

[![CI](https://github.com/Rihu20/gst-calc-india/actions/workflows/ci.yml/badge.svg)](https://github.com/Rihu20/gst-calc-india/actions)
![Python](https://img.shields.io/badge/python-3.9%2B-blue) ![License: MIT](https://img.shields.io/badge/license-MIT-green)

- Intra-state → CGST + SGST, or **UTGST** for Chandigarh, Ladakh, Lakshadweep, A&N, DNH&DD
- Inter-state, **SEZ** and **export** → IGST (or zero tax under **LUT**)
- Tax-**inclusive** back-calculation and tax-exclusive pricing
- Ad-valorem and specific (per-unit) **compensation cess**
- **Reverse charge** (tax computed, not collected)
- **Exempt / nil / non-GST / zero-rated** lines
- Line discounts (amount or %), invoice-level discount split pro-rata, rupee rounding
- Rate-wise summary, JSON-ready output, exact `Decimal` arithmetic, zero dependencies

## Install

```bash
pip install gst-calc-india
```

## Usage

### 1. Quick intra-state calculation

```python
from gst_calc_india import calculate_gst

r = calculate_gst(1000, 18, supplier_state="27", place_of_supply="27")
r.cgst, r.sgst, r.total        # (Decimal('90.00'), Decimal('90.00'), Decimal('1180.00'))
r.explanation
# ['Supplier state 27 (Maharashtra) = place of supply 27 (Maharashtra) -> intra-state supply: CGST + SGST',
#  'CGST 9% = 90.00; SGST 9% = 90.00']
```

### 2. Inter-state using GSTINs or state names

```python
calculate_gst(1000, 18, "27AAPFU0939F1ZV", "Karnataka").igst    # Decimal('180.00')
```

### 3. UTGST, tax-inclusive price

```python
r = calculate_gst(1180, 18, "04", "04", inclusive=True)   # Chandigarh
r.taxable_value, r.cgst, r.utgst    # (Decimal('1000.00'), Decimal('90.00'), Decimal('90.00'))
```

### 4. SEZ / export, with or without LUT

```python
calculate_gst(1000, 18, "27", "27", sez=True).igst                  # Decimal('180.00')  supply TO an SEZ
calculate_gst(1000, 18, "27", "27", sez=True, lut=True).total_tax    # Decimal('0')       zero-rated under LUT
calculate_gst(1000, 18, "27", "96", export=True, lut=True).total_tax  # Decimal('0')
# supply BY an SEZ unit to the DTA: inter-state but NOT zero-rated, LUT ignored
calculate_gst(1000, 18, "27", "27", sez=True, sez_direction="by").igst   # Decimal('180.00')
```

### 4a. State abbreviations and the GST 2.0 rate check

```python
calculate_gst(1000, 18, "MH", "ka").igst            # 2-letter codes, any case (OR/OD, TS/TG, UK/UT too)
r = calculate_gst(1000, 12, "DL", "DL", invoice_date="2025-10-01")
r.warnings   # ['WARNING: 12% slab was removed for most goods/services from 22-09-2025 (GST 2.0) ...']
```

### 5. Full invoice with discounts, cess and rounding

```python
from gst_calc_india import calculate_invoice, LineItem

inv = calculate_invoice(
    [
        LineItem("Laptop", quantity=2, unit_price=45000, rate=18, hsn="8471", discount_percent=5),
        LineItem("Aerated drink", quantity=24, unit_price=40, rate=40, cess_rate=0),
        LineItem("Printed book", unit_price=350, rate=0, category="exempt"),
    ],
    supplier_state="29", place_of_supply="29",
    invoice_discount=500,      # split pro-rata before tax
    rounding="nearest",        # nearest | up | down | none
)
inv.taxable_value, inv.total_tax, inv.round_off, inv.invoice_value
inv.rate_summary              # rate-wise taxable value and tax heads
inv.to_dict()                 # JSON-ready
```

### 6. Reverse charge

```python
inv = calculate_invoice([LineItem("Advocate fees", unit_price=10000, rate=18)],
                        "27", "27", reverse_charge=True)
inv.cgst, inv.amount_collectable   # (Decimal('900.00'), Decimal('10000'))
```

## Configuration

Rate slabs, UTGST state codes and rounding defaults live in
`src/gst_calc_india/data/gst_config.json`; state codes in `data/state_codes.json`.
Each has `source` and `last_verified`. A line with an unusual rate is calculated
but listed in `warnings`. See [VERIFY.md](VERIFY.md).

**Known behaviour:** tax is rounded per line (2 decimals, half-up). With
tax-inclusive prices this can create a 1-paisa difference (`100 incl. 18%` →
`84.75 + 7.63 + 7.63 = 100.01`); this is shown, not hidden.

> ⚠️ This library does the arithmetic. Determining the *place of supply* itself
> (Sec 10–13 IGST Act) and the correct rate for an item is your responsibility.

## हिंदी सारांश

`gst-calc-india` GST की गणना करता है — सप्लायर राज्य और प्लेस ऑफ सप्लाई देखकर तय करता है
कि CGST+SGST (या UTGST) लगेगा या IGST। सेस, रिवर्स चार्ज, SEZ/एक्सपोर्ट (LUT सहित),
छूट/निल/नॉन-GST, डिस्काउंट और राउंडिंग वाले पूरे इनवॉइस का टोटल बनाता है, और हर फैसले
का कारण (explanation) भी बताता है।

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and [GOOD_FIRST_ISSUES.md](GOOD_FIRST_ISSUES.md).
Rate changes **must** cite the CBIC notification.

## License

MIT © Himanshu Dhyani
