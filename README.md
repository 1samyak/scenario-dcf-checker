# Scenario DCF checker

When a DCF spreadsheet silently displays an impossible terminal-growth combination, an enormous number can look like a legitimate valuation. This checker keeps assumptions, discounted cash flows, value bridge and sensitivity cells together. Invalid cells receive a reason instead of a number.

![Fictional DCF value bridge: 2,095.02 forecast PV, 5,405.16 terminal PV and 6,250.18 equity value.](example-preview.svg)

[View the example report source](workbook-example.html) — download and open locally to interact with or view the complete report.

## Run a printable workbook

Python 3.10+, standard library only.

```sh
git clone https://github.com/1samyak/scenario-dcf-checker.git
cd scenario-dcf-checker
python scenario_dcf_checker.py workbook-example.json --html workbook.html > report.json
```

Open `workbook.html` locally. You can also download and open the [pre-generated synthetic workbook](workbook-example.html). It works offline: there is no JavaScript, remote font, tracker, pricing feed or sign-in. Tables are keyboard-focusable; invalid outcomes and the base cell are labelled in text rather than indicated by color alone.

### Example: a fictional manufacturer

All values in the supplied [workbook example](workbook-example.json) are synthetic INR millions. The five explicit annual FCF forecasts are 480, 515, 580, 640 and 720, with an 11.5% discount rate, 3.5% perpetual growth and net debt of 1,250.

| Value component | INR million |
| --- | ---: |
| Present value of explicit forecasts | 2,095.02 |
| Present value of terminal cash flows | 5,405.16 |
| Enterprise value | 7,500.18 |
| Less net debt | 1,250.00 |
| Equity value | 6,250.18 |

The 5×5 grid includes an intentionally invalid combination: discount rate 8%, perpetual growth 9%. That cell has an explanation, not a negative terminal-value calculation. The other 24 cells are valid under the supplied formula assumptions. The grid is not a directional signal.

## CLI and library

```sh
python scenario_dcf_checker.py example.json
python scenario_dcf_checker.py workbook-example.json --html - > report.html
python -m unittest -v
```

The original CLI emits JSON with Decimal values as strings; using `--html PATH` additionally writes the workbook, while `--html -` emits only HTML to stdout. `analyze(payload)` returns the calculations and `render_html(payload)` returns an offline report string. Optional `label`, `currency_units` and ISO `as_of` fields document the supplied inputs. The HTML display rounds numbers; the JSON preserves decimal calculation precision.

## Model boundaries

Cash flows are supplied annual end-of-year unlevered forecasts in a single currency and scale. Net debt must be from the same valuation date. A terminal-year cash flow grows once before using a perpetuity; positive discount rate and growth strictly below the discount rate are required, with positive terminal FCF. The tool flags a high terminal-value share and marks invalid grid combinations.

The sensitivity analysis changes only discount rate and terminal growth, leaving FCF and net debt constant. It does not dynamically remodel revenue, margins, FX or financing. No minority-interest, non-operating asset or share-count adjustments are made. The simplified model is inappropriate for distressed firms, financial institutions, non-positive terminal FCF or inconsistent real/nominal assumptions. Inputs are not verified forecasts and no default discount rate, market price or investment recommendation is supplied.

MIT licensed.
