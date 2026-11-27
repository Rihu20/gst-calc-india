# Changelog

All notable changes to this project are documented here. Format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[SemVer](https://semver.org/).

## [Unreleased]

### Added
- `resolve_state` accepts 2-letter abbreviations (DL, UP, MH, KA, TN …, any case) and
  alternates (OR/OD, TS/TG, UK/UT). `alpha` and `alternates` fields in `data/state_codes.json`.
- `invoice_date` parameter: warns when 12% or 28% is used on/after the GST 2.0 date
  (22-Sep-2025, kept in `gst_config.json` → `gst_2_0`). `QuickResult.warnings`.

### Fixed
- SEZ logic: new `sez_direction="to"|"by"` (default `"to"`). Supplies *by* an SEZ to the
  DTA are inter-state but no longer treated as zero-rated: IGST is charged, LUT ignored,
  and the explanation says so.

## [0.1.0] - 2026-11-27

### Added
- `determine_supply` (intra/inter, UTGST, SEZ, export, LUT, reverse charge).
- `calculate_gst` for single amounts (inclusive/exclusive, cess).
- `calculate_invoice` with line items, discounts, invoice discount, cess,
  exempt/nil/non-GST/zero-rated lines, rounding modes, rate summary, explanations.
- Config files for rate slabs, UTGST codes, rounding and state codes.
