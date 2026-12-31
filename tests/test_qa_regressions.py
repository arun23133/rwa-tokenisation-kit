import unittest
from src.compliance import HolderState, TransferPolicy, check_mint, check_transfer
from src.rwa_calculator import distribute_dividend, irr_pct

class TestQARegressions(unittest.TestCase):
    def test_dividend_never_overpays(self):
        r = distribute_dividend(2, {"a": 1, "b": 1, "c": 1})
        self.assertEqual(r["paid_gross"], 2.0)
        self.assertEqual(r["undistributed"], 0.0)
    def test_dividend_nan_withholding_rejected(self):
        with self.assertRaises(ValueError):
            distribute_dividend(100, {"a": 1}, withholding_pct=float("nan"))
    def test_nan_amount_not_allowed_by_compliance(self):
        with self.assertRaises(ValueError):
            check_transfer(HolderState("a", True, balance=10), HolderState("b", True),
                           float("nan"), TransferPolicy())
    def test_mint_checks_jurisdiction_and_cap(self):
        r = check_mint(HolderState("b", True, balance=900, jurisdiction="XX"), 200,
                       TransferPolicy(total_supply=1000, max_holding_pct=50,
                                      blocked_jurisdictions=frozenset({"XX"})))
        self.assertFalse(r.allowed)
        self.assertGreaterEqual(len(r.violations), 2)
    def test_irr_rejects_nan(self):
        with self.assertRaises(ValueError):
            irr_pct([-100, float("nan")])
if __name__ == "__main__":
    unittest.main()
