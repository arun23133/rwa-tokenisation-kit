import unittest
from datetime import date
from src.cli import main as cli_main
from src.rwa_calculator import *

class TestRwaCalculator(unittest.TestCase):
    def setUp(self):
        self.e = AssetEconomics(500_000, 10_000, 36_000, 6_000, 3.0)
    def test_price_per_token(self): self.assertAlmostEqual(price_per_token(self.e), 50.0)
    def test_net_income_and_yield(self):
        self.assertAlmostEqual(annual_net_income(self.e), 30_000)
        self.assertAlmostEqual(net_yield_pct(self.e), 6.0)
        self.assertAlmostEqual(gross_yield_pct(self.e), 7.2)
        self.assertAlmostEqual(expense_ratio_pct(self.e), 6000/36000*100)
    def test_monthly_distribution(self): self.assertAlmostEqual(monthly_distribution_per_token(self.e), 0.25)
    def test_investor_income(self):
        self.assertAlmostEqual(investor_annual_income(self.e, 100), 300.0)
        with self.assertRaises(ValueError): investor_annual_income(self.e, 10_001)
        with self.assertRaises(ValueError): investor_annual_income(self.e, -1)
    def test_projection_and_total_return(self):
        self.assertAlmostEqual(projected_value(self.e, 2), 500_000*1.03**2)
        self.assertAlmostEqual(total_return_pct(self.e, 1), 9.0)
    def test_tokens_for_budget(self):
        self.assertAlmostEqual(tokens_for_budget(self.e, 1_000), 20.0)
        with self.assertRaises(ValueError): tokens_for_budget(self.e, -5)
    def test_occupancy(self):
        e = AssetEconomics(500_000, 10_000, 36_000, 6_000, occupancy_pct=50)
        self.assertAlmostEqual(annual_net_income(e), 12_000)
        self.assertAlmostEqual(break_even_occupancy_pct(self.e), 6000/36000*100)
    def test_dscr_and_cap_rate(self):
        e = AssetEconomics(500_000, 10_000, 36_000, 6_000, debt_service_annual=20_000)
        self.assertAlmostEqual(debt_service_coverage_ratio(e), 1.5)
        self.assertIsNone(debt_service_coverage_ratio(self.e))
        self.assertAlmostEqual(value_by_cap_rate(30_000, 6), 500_000)
        with self.assertRaises(ValueError): value_by_cap_rate(30_000, 0)
    def test_cashflow_schedule(self):
        rows = cashflow_schedule(self.e, 3, income_growth_pct=10)
        self.assertEqual(len(rows), 3); self.assertAlmostEqual(rows[1]["gross_income"], 39_600)
        with self.assertRaises(ValueError): cashflow_schedule(self.e, 0)
    def test_irr(self):
        self.assertAlmostEqual(irr_pct([-100, 110]), 10.0, places=4)
        with self.assertRaises(ValueError): irr_pct([100, 110])
    def test_sensitivity_grid(self):
        rows = sensitivity(self.e)
        self.assertEqual(len(rows), 16)
        self.assertTrue(all("net_yield_pct" in r for r in rows))
    def test_dividend_split_withholding(self):
        r = distribute_dividend(1000, {"alice": 100, "bob": 300}, withholding_pct=10)
        self.assertAlmostEqual(r["paid_gross"], 1000.0); self.assertAlmostEqual(r["undistributed"], 0.0)
        self.assertAlmostEqual(r["payouts"][0].net, 225.0)
    def test_dividend_min_payout_and_dust_reconciles(self):
        r = distribute_dividend(100, {"a": 1, "b": 999}, min_payout=1.0)
        self.assertAlmostEqual(r["paid_gross"] + r["undistributed"], 100.0)
        self.assertEqual(len(r["payouts"]), 1)
    def test_dividend_validation(self):
        with self.assertRaises(ValueError): distribute_dividend(100, {})
        with self.assertRaises(ValueError): distribute_dividend(-1, {"a": 1})
        with self.assertRaises(ValueError): distribute_dividend(100, {"a": 0})
    def test_nav_history(self):
        h = NavHistory(); h.add(date(2026,1,1), 480_000, 10_000); h.add(date(2026,7,1), 500_000, 10_000)
        s = h.summary(); self.assertAlmostEqual(s["latest_nav"], 50.0)
        self.assertGreater(s["total_change_pct"], 4)
        with self.assertRaises(ValueError): h.add(date(2026,1,1), 1, 1)
    def test_portfolio_summary(self):
        s = portfolio_summary([self.e, AssetEconomics(500_000, 5_000, 10_000, 0)])
        self.assertAlmostEqual(s["total_value"], 1_000_000)
        self.assertAlmostEqual(s["concentration_hhi"], 0.5)
        with self.assertRaises(ValueError): portfolio_summary([])
    def test_invalid_inputs(self):
        for args in [(0,10_000,36_000),(500_000,0,36_000),(500_000,10_000,-1)]:
            with self.assertRaises(ValueError): AssetEconomics(*args)
        with self.assertRaises(ValueError): AssetEconomics(1,1,1,occupancy_pct=101)
        with self.assertRaises(ValueError): AssetEconomics(float("nan"),1,1)
    def test_cli_demo_and_errors(self):
        self.assertEqual(cli_main(["demo"]), 0)
        self.assertEqual(cli_main(["value","--asset-value","500000","--tokens","10000","--income","36000"]), 0)
        self.assertEqual(cli_main(["dividend","--amount","100","--holding","bad"]), 2)
        self.assertEqual(cli_main(["report","--format","json"]), 0)

if __name__ == "__main__":
    unittest.main()
