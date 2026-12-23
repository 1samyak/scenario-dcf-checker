import unittest
import json
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

from scenario_dcf_checker import analyze


class TestReport(unittest.TestCase):
    def fixture(self):
        return json.loads(Path(__file__).with_name("example.json").read_text())

    def test_one_year(self):
        d={"annual_cash_flows":[100],"discount_rate":".1","terminal_growth":0,"net_debt":0}
        self.assertAlmostEqual(analyze(d)["base_case"]["enterprise_value"],Decimal(1000))
    def test_base_validation(self):
        d=self.fixture();d["terminal_growth"]=.1
        with self.assertRaises(ValueError):analyze(d)
    def test_invalid_grid_cell(self):
        r=analyze(self.fixture())
        invalid=[x for x in r["sensitivity"] if x["status"]=="invalid"]
        self.assertEqual(len(invalid),2)
    def test_monotonicity(self):
        r=analyze(self.fixture());valid=[x for x in r["sensitivity"] if x["terminal_growth"]==Decimal(".02") and x["status"]=="valid"]
        self.assertEqual(len(valid),3)
        self.assertGreater(valid[0]["enterprise_value"],valid[-1]["enterprise_value"])
    def test_duplicate_axis(self):
        d=self.fixture();d["sensitivity_rates"]=[.1,.1]
        with self.assertRaises(ValueError):analyze(d)
    def test_negative_terminal(self):
        d=self.fixture();d["annual_cash_flows"][-1]=-1
        with self.assertRaises(ValueError):analyze(d)
    def test_net_debt(self):
        r=analyze(self.fixture())["base_case"];self.assertEqual(r["enterprise_value"]-r["equity_value"],Decimal(50))

if __name__ == "__main__":
    unittest.main()
