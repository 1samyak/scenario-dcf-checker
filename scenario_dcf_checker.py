"""Audit discounted cash-flow scenarios, terminal assumptions and sensitivity consistency."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from datetime import date
from decimal import Decimal, InvalidOperation


def number(value, label):
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{label}: expected a finite number")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"{label}: expected a finite number") from None
    if not result.is_finite():
        raise ValueError(f"{label}: expected a finite number")
    return result


def nonnegative(value, label):
    result = number(value, label)
    if result < 0:
        raise ValueError(f"{label}: cannot be negative")
    return result


def iso(value):
    if not isinstance(value, str):
        raise ValueError("date must be YYYY-MM-DD")
    parsed = date.fromisoformat(value)
    if str(parsed) != value:
        raise ValueError("date must be YYYY-MM-DD")
    return parsed


def identifier(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label}: nonempty text required")
    return value.strip()


def valuation(cash, rate, growth, net_debt):
    if rate <= 0:
        raise ValueError("discount rate must be positive")
    if growth <= -1 or growth >= rate:
        raise ValueError("growth must be greater than -100% and less than discount rate")
    if cash[-1] <= 0:
        raise ValueError("terminal-year cash flow must be positive")
    pv=sum((amount/(1+rate)**(i+1) for i,amount in enumerate(cash)),Decimal(0))
    terminal=cash[-1]*(1+growth)/(rate-growth)
    discounted_terminal=terminal/(1+rate)**len(cash)
    ev=pv+discounted_terminal
    return {"pv_forecast":pv,"pv_terminal":discounted_terminal,"enterprise_value":ev,
            "equity_value":ev-net_debt,"terminal_fraction":discounted_terminal/ev if ev>0 else None}


def analyze(data):
    flows=data["annual_cash_flows"]
    if not isinstance(flows,list) or not 1<=len(flows)<=50:
        raise ValueError("provide 1 to 50 annual cash flows")
    cash=[number(x,"cash flow") for x in flows]
    net_debt=number(data["net_debt"],"net debt")
    rate=number(data["discount_rate"],"discount rate")
    growth=number(data["terminal_growth"],"terminal growth")
    base=valuation(cash,rate,growth,net_debt)
    rates=[number(x,"sensitivity rate") for x in data.get("sensitivity_rates",[rate])]
    growths=[number(x,"sensitivity growth") for x in data.get("sensitivity_growths",[growth])]
    if not rates or not growths or len(rates)*len(growths)>400:
        raise ValueError("sensitivity grid must contain 1 to 400 cells")
    if len(set(rates))!=len(rates) or len(set(growths))!=len(growths):
        raise ValueError("duplicate sensitivity axis")
    grid=[]
    for r in sorted(rates):
        for g in sorted(growths):
            row={"discount_rate":r,"terminal_growth":g}
            try: row.update(valuation(cash,r,g,net_debt));row["status"]="valid"
            except ValueError as exc:row.update(status="invalid",reason=str(exc))
            grid.append(row)
    return {"base_case":base,"discount_rate":rate,"terminal_growth":growth,"sensitivity":grid,
            "warnings":["Terminal value exceeds 80% of enterprise value; check assumptions"]
            if base["terminal_fraction"] is not None and base["terminal_fraction"]>Decimal(".8") else []}

def render_html(data, report=None):
    """Produce a self-contained, escaped sensitivity workbook from one scenario.

    Pass the report returned by analyze(data) to reuse the calculated grid;
    if omitted, calculate it here. Display values round to two decimal places;
    the original exact base and each cell are preserved in the JSON CLI report.
    """
    if report is None:
        report = analyze(data)
    from html import escape

    def e(value):
        return escape(str(value), quote=True)

    def money(value):
        return "Not available" if value is None else f"{value:,.2f}"

    def pct(value):
        return "Not available" if value is None else f"{value * 100:.2f}%"

    def cell_money(value):
        return e(money(value))

    label = identifier(data.get("label", "Untitled scenario"), "label")
    units = identifier(data.get("currency_units", "User-supplied currency and scale"), "currency_units")
    as_of = str(iso(data["as_of"])) if "as_of" in data else "Not specified"
    cash = [number(x, "cash flow") for x in data["annual_cash_flows"]]
    net_debt = number(data["net_debt"], "net debt")
    rate = report["discount_rate"]
    growth = report["terminal_growth"]
    base = report["base_case"]
    rows = report["sensitivity"]
    rates = sorted({row["discount_rate"] for row in rows})
    growths = sorted({row["terminal_growth"] for row in rows})
    lookup = {(row["discount_rate"], row["terminal_growth"]): row for row in rows}
    valid_count = sum(row["status"] == "valid" for row in rows)
    invalid_count = len(rows) - valid_count

    # Unlike an unconditional chart, these proportions have meaning only when
    # both components are nonnegative and total enterprise value is positive.
    if base["pv_forecast"] >= 0 and base["pv_terminal"] >= 0 and base["enterprise_value"] > 0:
        terminal_bar = base["pv_terminal"] / base["enterprise_value"] * 100
        forecast_bar = Decimal(100) - terminal_bar
        # Only numeric format output is interpolated into CSS.
        composition = (
            '<div class="composition" role="img" aria-label="Present value composition: '
            f'{forecast_bar:.2f}% forecast cash flows, {terminal_bar:.2f}% terminal value">'
            f'<span class="flow-bar" style="width:{forecast_bar:.4f}%"></span>'
            f'<span class="terminal-bar" style="width:{terminal_bar:.4f}%"></span></div>'
            '<p class="legend"><span class="key flow-key"></span> Forecast cash flows '
            '<span class="key terminal-key"></span> Terminal value.</p>'
        )
    else:
        composition = '<p class="muted">Composition chart omitted for signed present values; see the exact bridge below.</p>'

    year_rows = []
    for year, cf in enumerate(cash, 1):
        df = (Decimal(1) + rate) ** (-year)
        year_rows.append(f'<tr><th scope="row">Year {year}</th><td>{cell_money(cf)}</td>'
                         f'<td>{df:.6f}</td><td>{cell_money(cf * df)}</td></tr>')
    terminal = cash[-1] * (1 + growth) / (rate - growth)
    flow_table = ''.join(year_rows)
    header = ''.join(f'<th scope="col">{pct(g)}</th>' for g in growths)
    grid_html = []
    for r in rates:
        cells = []
        for g in growths:
            row = lookup[(r,g)]
            if row["status"] == "invalid":
                cells.append(f'<td class="invalid"><strong>Invalid</strong><br><small>{e(row["reason"])}</small></td>')
            else:
                is_base = r == rate and g == growth
                marker = '<small class="base-marker">Base assumptions</small>' if is_base else ''
                classes = ' class="base"' if is_base else ''
                cells.append(f'<td{classes}>{cell_money(row["equity_value"])}{marker}</td>')
        grid_html.append(f'<tr><th scope="row">{pct(r)}</th>{"".join(cells)}</tr>')

    warnings = ''.join(f'<li>{e(warning)}</li>' for warning in report["warnings"])
    if warnings:
        warnings = f'<aside class="notice" aria-label="Model diagnostics"><strong>Diagnostics</strong><ul>{warnings}</ul></aside>'
    else:
        warnings = '<aside class="notice neutral" aria-label="Model diagnostics">No built-in concentration diagnostic triggered. This is not evidence of valuation accuracy.</aside>'
    base_in_grid = (rate,growth) in lookup
    base_grid_note = ('Base assumption cell is outlined when present.' if base_in_grid
                      else 'The supplied sensitivity axes omit the base assumptions; the base result is reported above.')

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{e(label)} | DCF sensitivity workbook</title>
<style>
:root{{--ink:#182b37;--muted:#455d6d;--border:#d5dfe3;--paper:#fff;--bg:#eef3f5;--blue:#245779;--terminal:#7560a4;--warn:#7e3714}}
*{{box-sizing:border-box}}
body{{margin:0;font:15px/1.55 system-ui,sans-serif;background:var(--bg);color:var(--ink)}}
main{{max-width:1100px;margin:auto;padding:24px}}
header{{border-bottom:2px solid var(--blue);padding:4px 0 18px;margin-bottom:20px}}
.eyebrow{{text-transform:uppercase;font-weight:700;letter-spacing:.1em;color:var(--blue);font-size:12px}}
h1{{font-size:clamp(1.8rem,4vw,2.8rem);margin:.25rem 0 .4rem;line-height:1.13}}
h2{{font-size:1.25rem;margin:0 0 12px}}
p{{margin:.5rem 0 1rem}}
.muted{{color:var(--muted)}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}}
.kpi,section{{background:var(--paper);border:1px solid var(--border);border-radius:10px;padding:18px}}
.kpi dt{{font-size:.85rem;font-weight:700;color:var(--muted)}}
.kpi dd{{margin:8px 0;font-weight:720;font-size:1.45rem;font-variant-numeric:tabular-nums}}
section{{margin:16px 0}}
.two-col{{display:grid;grid-template-columns:repeat(auto-fit,minmax(290px,1fr));gap:18px;align-items:start}}
dl.facts{{display:grid;grid-template-columns:minmax(110px,1fr) minmax(110px,1fr);gap:0;margin:0}}
.facts dt,.facts dd{{border-bottom:1px solid var(--border);padding:6px 0;margin:0}}
.facts dd{{text-align:right;font-variant-numeric:tabular-nums;font-weight:600;overflow-wrap:anywhere}}
.notice{{border-left:4px solid var(--warn);background:#fff0e8;padding:12px 16px;margin:14px 0;color:#572b15}}
.notice.neutral{{background:#eaf2f6;border-color:var(--blue);color:var(--ink)}}
.notice ul{{margin:.25rem 0}}
.composition{{height:22px;display:flex;border-radius:4px;overflow:hidden;border:1px solid var(--border)}}
.flow-bar,.flow-key{{background:var(--blue)}}.terminal-bar,.terminal-key{{background:var(--terminal)}}
.key{{width:.8em;height:.8em;display:inline-block;border-radius:2px;margin-right:.2em}}
.legend{{font-size:.85rem;color:var(--muted);margin-top:7px}}
.scroll{{overflow-x:auto;max-width:100%;padding-bottom:4px}}
.scroll:focus{{outline:2px solid var(--blue);outline-offset:2px}}
table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;white-space:nowrap}}
caption{{text-align:left;font-weight:600;font-size:.85rem;margin:0 0 9px;color:var(--muted)}}
th,td{{border:1px solid var(--border);padding:9px 10px;text-align:right}}
th{{background:#eaf2f6;font-weight:650}}
th[scope=row]{{text-align:left}}
td.invalid{{text-align:left;color:#7e3714;background:#fff0e8;white-space:normal;min-width:150px}}
td.base{{outline:2px solid var(--blue);outline-offset:-3px;background:#edf5f9}}
.base-marker{{display:block;font-size:.72rem;color:#245779;font-weight:700}}
footer{{font-size:.85rem;color:var(--muted);margin:20px 0}}
@media(max-width:600px){{main{{padding:13px}}.two-col{{grid-template-columns:1fr}}section,.kpi{{padding:13px}}}}
@media print{{body{{background:#fff}}main{{max-width:none;padding:0}}.scroll{{overflow:visible}}section{{break-inside:avoid}}}}
</style>
</head>
<body><main>
<header><div class="eyebrow">Scenario DCF Checker / Offline workbook</div>
<h1>{e(label)}</h1><p class="muted">Valuation date: {e(as_of)} &middot; Units: {e(units)}</p>
<p>Input-driven model audit only. No market price, rating, recommendation or default valuation assumptions.</p></header>
<dl class="kpis" aria-label="Base scenario values">
<div class="kpi"><dt>Enterprise value</dt><dd>{cell_money(base["enterprise_value"])}</dd></div>
<div class="kpi"><dt>Equity value</dt><dd>{cell_money(base["equity_value"])}</dd></div>
<div class="kpi"><dt>PV terminal share</dt><dd>{pct(base["terminal_fraction"])}</dd></div>
<div class="kpi"><dt>Valid sensitivity cells</dt><dd>{valid_count} / {len(rows)}</dd></div></dl>
{warnings}
<section>
<h2>Assumptions &amp; value bridge</h2>
<div class="two-col">
<div><h3>Base assumptions</h3><dl class="facts"><dt>WACC / discount rate</dt><dd>{pct(rate)}</dd>
<dt>Perpetual growth</dt><dd>{pct(growth)}</dd><dt>Forecast years</dt><dd>{len(cash)}</dd>
<dt>Terminal year FCF</dt><dd>{cell_money(cash[-1])}</dd>
<dt>Next-year terminal FCF</dt><dd>{cell_money(cash[-1]*(1+growth))}</dd>
<dt>Undiscounted terminal value</dt><dd>{cell_money(terminal)}</dd></dl></div>
<div><h3>Present value composition</h3>{composition}<dl class="facts">
<dt>Forecast PV</dt><dd>{cell_money(base["pv_forecast"])}</dd><dt>Terminal PV</dt><dd>{cell_money(base["pv_terminal"])}</dd>
<dt>Enterprise value</dt><dd>{cell_money(base["enterprise_value"])}</dd><dt>Less net debt</dt><dd>{cell_money(net_debt)}</dd>
<dt>Equity value</dt><dd>{cell_money(base["equity_value"])}</dd></dl></div>
</div></section>
<section><h2>Forecast cash-flow schedule</h2><div class="scroll" tabindex="0" role="region" aria-label="Forecast table">
<table><caption>End-of-year cash flows discounted using the base rate. Display rounded; calculations use Decimal.</caption>
<thead><tr><th scope="col">Period</th><th scope="col">Unlevered FCF</th><th scope="col">Discount factor</th><th scope="col">Present value</th></tr></thead>
<tbody>{flow_table}</tbody><tfoot><tr><th scope="row" colspan="3">Total forecast PV</th><td>{cell_money(base["pv_forecast"])}</td></tr></tfoot></table></div></section>
<section><h2>Equity-value sensitivity</h2><p>{valid_count} valid, {invalid_count} invalid combinations. {e(base_grid_note)}
The grid is a numerical scenario comparison, not a directional signal.</p>
<div class="scroll" tabindex="0" role="region" aria-label="WACC by perpetual growth grid">
<table><caption>Rows = discount rate; columns = perpetual growth. Values are equity values in the supplied units.</caption>
<thead><tr><th scope="col">WACC ↓ / growth →</th>{header}</tr></thead>
<tbody>{''.join(grid_html)}</tbody></table></div></section>
<section><h2>Model boundaries</h2><p>Discounting assumes annual end-of-year unlevered cash flows, one currency and scale, internally consistent real or nominal inputs, positive discount rates and positive terminal-year free cash flow. Perpetual growth must be greater than −100% and strictly below the discount rate. Net debt is supplied by the user; the simple EV-to-equity bridge does not adjust for minority interests, non-operating assets or share counts.</p>
<p>Terminal share is a sensitivity diagnostic, not a risk score. Invalid assumptions are never treated as zero-value cells. No forecasts, probabilities, peer multiples, live prices or investment advice are generated.</p></section>
<footer>Generated deterministically from supplied inputs; report contains no scripts, external fonts, tracking, remote assets or network requests. Keep the JSON input and report for reproducibility.</footer>
</main></body></html>
"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSON input file, or - for stdin")
    parser.add_argument("--html", metavar="PATH", help="write an offline HTML workbook; - emits HTML to stdout instead of JSON")
    args = parser.parse_args(argv)
    try:
        if args.input == "-":
            data = json.load(sys.stdin, parse_float=Decimal)
        else:
            with open(args.input, encoding="utf-8") as stream:
                data = json.load(stream, parse_float=Decimal)
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        report = analyze(data)
        if args.html:
            document = render_html(data, report)
            if args.html == "-":
                print(document, end="")
                return 0
            if args.input != "-" and Path(args.html).resolve() == Path(args.input).resolve():
                raise ValueError("HTML output cannot overwrite the input file")
            Path(args.html).write_text(document, encoding="utf-8")
        print(json.dumps(report, default=str, indent=2, sort_keys=True))
    except (OSError, KeyError, TypeError, ValueError, ArithmeticError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
