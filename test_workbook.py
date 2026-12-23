import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

from scenario_dcf_checker import analyze, render_html

HERE = Path(__file__).resolve().parent


class ReportParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.attrs = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.append((tag,dict(attrs)))

    def handle_data(self, data):
        self.text.append(data)


class TestWorkbook(unittest.TestCase):
    def fixture(self):
        return json.loads((HERE / "workbook-example.json").read_text(), parse_float=Decimal)

    def test_html_reports_valid_and_invalid_cells(self):
        data = self.fixture()
        document = render_html(data)
        report = analyze(data)
        invalid_count = sum(r["status"] == "invalid" for r in report["sensitivity"])
        self.assertEqual(invalid_count, 1)
        self.assertEqual(document.count('class="invalid"'), invalid_count)
        self.assertIn("24 valid, 1 invalid combinations", document)

    def test_base_case_and_values(self):
        data = self.fixture()
        document = render_html(data)
        result = analyze(data)["base_case"]
        self.assertEqual(document.count('class="base"'), 1)
        for name in ("pv_forecast", "pv_terminal", "enterprise_value", "equity_value"):
            self.assertIn(f'{result[name]:,.2f}', document)
        self.assertIn("Next-year terminal FCF", document)

    def test_deterministic_html(self):
        data = self.fixture()
        baseline = render_html(data)
        data["sensitivity_rates"].reverse()
        data["sensitivity_growths"].reverse()
        self.assertEqual(baseline, render_html(data))

    def test_accessible_tables_and_offline(self):
        parser = ReportParser()
        parser.feed(render_html(self.fixture()))
        self.assertEqual(parser.tags.count("table"), 2)
        self.assertEqual(parser.tags.count("caption"), 2)
        self.assertIn(("html", {"lang": "en"}), parser.attrs)
        self.assertNotIn("script", parser.tags)
        self.assertNotIn("iframe", parser.tags)
        self.assertFalse(any("src" in attr or "href" in attr for _, attr in parser.attrs))
        self.assertTrue(any(k=="th" and a.get("scope")=="col" for k,a in parser.attrs))
        self.assertTrue(any(k=="th" and a.get("scope")=="row" for k,a in parser.attrs))

    def test_untrusted_labels_are_escaped(self):
        data = self.fixture()
        data["label"] = '<script>bad()</script>'
        data["currency_units"] = '<img src=x onerror="bad()">'
        html = render_html(data)
        parser = ReportParser()
        parser.feed(html)
        self.assertNotIn("script", parser.tags)
        self.assertNotIn("img", parser.tags)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&lt;img", html)

    def test_signed_pv_omits_chart(self):
        data = self.fixture()
        data["annual_cash_flows"] = [-10000, 200]
        document = render_html(data)
        self.assertIn("Composition chart omitted", document)
        self.assertNotIn('class="flow-bar"', document)

    def test_grid_omits_base_assumption(self):
        data = self.fixture()
        data["sensitivity_rates"] = [Decimal("0.08")]
        document = render_html(data)
        self.assertIn("omit the base assumptions", document)
        self.assertNotIn('class="base"', document)

    def test_cli_file_and_json(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "workbook.html"
            result = subprocess.run([sys.executable, str(HERE/"scenario_dcf_checker.py"), str(HERE/"workbook-example.json"), "--html", str(output)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["base_case"]["equity_value"], str(analyze(self.fixture())["base_case"]["equity_value"]))
            self.assertTrue(output.read_text().startswith("<!doctype html>"))

    def test_cli_stdout_html_and_input_guard(self):
        path = str(HERE/"workbook-example.json")
        command = [sys.executable, str(HERE/"scenario_dcf_checker.py")]
        result = subprocess.run(command+[path,"--html","-"],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue(result.stdout.startswith("<!doctype html>"))
        with tempfile.TemporaryDirectory() as directory:
            fixture=Path(directory)/"input.json"
            original=(HERE/"workbook-example.json").read_text()
            fixture.write_text(original)
            result=subprocess.run(command+[str(fixture),"--html",str(fixture)],capture_output=True,text=True)
            self.assertEqual(result.returncode,2)
            self.assertEqual(fixture.read_text(),original)

    def test_invalid_base_does_not_emit_report(self):
        data = self.fixture()
        data["terminal_growth"] = data["discount_rate"]
        with self.assertRaisesRegex(ValueError,"growth"):
            render_html(data)


if __name__ == "__main__":
    unittest.main()
