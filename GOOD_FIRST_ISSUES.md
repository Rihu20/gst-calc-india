# Good First Issues

1. **CLI** — `gst-calc 1000 --rate 18 --from 27 --to 29 [--inclusive]` printing
   the split and explanation. Add `[project.scripts]` entry + tests.

2. **Credit / debit note helper** — `calculate_note(original_invoice, lines)`
   that returns negative-signed values for GSTR-1 CDNR reporting.

3. **Tax-inclusive "balancing" mode** — option to adjust the last tax head so
   that taxable + tax exactly equals the inclusive price (no 1-paisa drift).

4. **TCS on e-commerce** — compute Sec 52 TCS on net taxable value with the rate
   read from config.

5. **Composition dealer mode** — flat-rate tax for composition taxpayers (rates
   in config, no ITC, "bill of supply" wording in explanation).
