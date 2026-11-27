# Items to verify against official sources

| # | Item | Where | Why unsure | Check against |
|---|------|-------|-----------|---------------|
| 1 | Rate slab list `[0, 0.1, 0.25, 1, 1.5, 3, 5, 6, 7.5, 12, 18, 28, 40]` | `data/gst_config.json` → `allowed_rates` | GST 2.0 (effective 22-Sep-2025) moved most goods to 5%/18%/40%; confirm whether 12%/28% remain for any items, and whether 6% / 7.5% / 1% are still in use | Notification 9/2025-CT(Rate) and later amendments on cbic-gst.gov.in |
| 2 | Compensation cess: still levied? on which items? | README examples; `cess_rate` input | Cess on most goods ended with GST 2.0; tobacco cess continues until loans repaid. Library only computes what you pass. | GST Council 56th meeting press release; Compensation Cess notifications |
| 3 | UTGST codes `04, 25, 26, 31, 35, 38, 97` | `data/gst_config.json` → `utgst_codes` | Confirm Ladakh (38) and "Other Territory" (97) use UTGST; confirm J&K (01) uses SGST post-2019 | UTGST Act Sec 2(8); J&K Reorganisation Act |
| 4 | Foreign country place of supply code `96` | `data/gst_config.json` | Used in GSTR-1 / e-invoice schemas; confirm | GSTR-1 JSON schema |
| 5 | SEZ: supplies **to** an SEZ are inter-state and zero-rated (Sec 7(5)(b), Sec 16); supplies **by** an SEZ to the DTA are treated as inter-state (Sec 7(5)(b)) but not zero-rated, so IGST is charged and LUT ignored (`sez_direction="by"`) | `calculator.py::determine_supply` | Goods cleared from an SEZ to the DTA are generally treated as imports (customs duty + IGST via bill of entry); the `by` mode models only the GST invoice side. Confirm for services and for goods. | IGST Act Sec 7(5), Sec 16; SEZ Act 2005 Sec 30 |
| 5a | GST 2.0 warning: 12%/28% on invoices dated on/after 22-Sep-2025 | `data/gst_config.json` → `gst_2_0` | Effective date and the list of removed slabs; some items keep 28% (tobacco) | Notification 9/2025-CT(Rate) |
| 5b | State abbreviations (`alpha` / `alternates`), e.g. AP→37, OD/OR, TS/TG, UK/UT, CG/CT, DN/DH, BR/BH | `data/state_codes.json` | No single official list; based on vehicle-registration / portal usage | GST portal |
| 6 | Invoice discount reduces taxable value only if shown on invoice (Sec 15(3)(a)) | `calculate_invoice(invoice_discount=...)` | Post-supply discounts need agreement + ITC reversal (Sec 15(3)(b)); not modelled | CGST Act Sec 15 |
| 7 | Rounding: tax rounded per line to 2 decimals, invoice total to nearest rupee | `data/gst_config.json` → `rounding` | Business practice; Sec 170 applies to amounts payable in returns | CGST Act Sec 170 |
| 8 | Reverse charge `invoice_value` includes tax; `amount_collectable` excludes it | `calculator.py` | Confirm how you report RCM invoice value in GSTR-1 | GSTR-1 FAQ |
