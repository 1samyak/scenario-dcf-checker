# scenario-dcf-checker

Audit discounted cash-flow scenarios, terminal assumptions and sensitivity consistency.

## Quick start

Python 3.10+, standard library only. No API key or market-data feed.

```sh
python scenario_dcf_checker.py example.json
python scenario_dcf_checker.py workbook-example.json --html workbook.html
python -m unittest -v
```

To integrate into a pipeline, import `analyze(payload)` or pass a JSON object on stdin with `python scenario_dcf_checker.py -`.
Successful runs emit a JSON report. Decimal outputs serialize as strings to preserve precision. Malformed input exits with status 2 and an error on stderr.

## Offline sensitivity workbook

Open the generated `workbook.html` directly in any modern browser, even without internet access. Or download and open [the pre-generated synthetic example](workbook-example.html). It contains the exact same base scenario and sensitivity calculations as the JSON output, rounded for readability.

**Why it exists:** a spreadsheet that returns a blank cell or enormous terminal value can conceal assumptions that are mathematically invalid. This tool keeps the model inputs, discounted flow schedule and value bridge together, then names the invalid rate/growth combinations explicitly. It makes audit findings portable without emailing an editable spreadsheet or relying on a proprietary app.

```sh
python scenario_dcf_checker.py workbook-example.json --html workbook.html > report.json
```

The CLI writes the HTML to the requested file and retains JSON on stdout, preserving the original automation interface. Use `--html -` to emit only HTML on stdout. The report has no JavaScript, tracking, external assets, internet calls or pricing sources. Keyboard-focusable tables, textual invalid-case explanations and printed value labels avoid relying on color alone.

**Worked synthetic comparison** (INR millions, no real issuer):
- Given the explicit assumptions in `workbook-example.json`, five annual FCF amounts are 480, 515, 580, 640 and 720.
- With WACC/discount rate 11.5%, perpetual growth 3.5%, and supplied net debt of 1,250, the forecast PV is 2,095.02, terminal PV is 5,405.16 and illustrative equity value is 6,250.18.
- The sensitivity axes include an intentionally inconsistent WACC of 8% with growth of 9%. Instead of returning an unreliable negative terminal value, the checker marks that cell **Invalid** and explains why. The remaining 24 grid cells are present. That is an audit finding, not an investment conclusion.

Use optional `label`, `currency_units` and ISO `as_of` fields in the HTML report to keep input lineage clear. They are user-provided report labels, not verified market information. The JSON calculation API (`analyze`) remains unchanged. The `render_html(payload)` function generates a standalone report as a string for integration into a dev pipeline.

### Important conventions

Sensitivity changes only discount rate and perpetual growth; forecast cash flows and net debt remain constant. It does not automatically re-model revenue, margins, FX or debt for each scenario. Cash flows are annual end-of-period unlevered cash flows; all values must use the same currency and reporting scale. No default WACC, growth, market price or risk recommendation is supplied.

## Example input

```json
{
  "annual_cash_flows": [
    100,
    110,
    120
  ],
  "discount_rate": 0.1,
  "terminal_growth": 0.02,
  "net_debt": 50,
  "sensitivity_rates": [
    0.08,
    0.1,
    0.12
  ],
  "sensitivity_growths": [
    0,
    0.02,
    0.1
  ]
}
```

## Interpretation and boundaries

Inputs are annual end-of-year unlevered cash flows (one currency and scale), discount rate and perpetual growth as decimals, and net debt on the same valuation date. Cash flows are discounted explicitly; terminal-year cash flow grows once, then discounted perpetuity is added. Invalid sensitivity cells are labelled instead of inventing a value. A high terminal-value fraction is a diagnostic, not a risk rating. Not suitable for financial institutions, distressed firms, negative terminal normalized FCF or inconsistent real/nominal assumptions. No market price or target recommendation is produced.

All included numbers are synthetic. The tool is for audit and software-development use, not investment recommendations or an assertion of regulatory/accounting compliance.

MIT licensed.
