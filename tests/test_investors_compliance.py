import unittest
from datetime import date, timedelta
from src.compliance import HolderState, TransferPolicy, check_mint, check_transfer
from src.investors import Investor, InvestorRegistry, KycStatus
from src.reports import cashflows_csv, full_report, investor_report, to_markdown
from src.rwa_calculator import AssetEconomics

def verified(**kw):
    inv = Investor(kw.pop("investor_id","i1"), kw.pop("wallet","0xA"), kw.pop("jurisdiction","IN-KA"), **kw)
    inv.transition(KycStatus.DOCUMENTS_SUBMITTED, on=date(2026,1,1))
    inv.transition(KycStatus.VERIFIED, on=date(2026,1,2))
    return inv

class TestInvestors(unittest.TestCase):
    def test_happy_path_and_eligibility(self):
        inv = verified(accredited=True)
        ok, reasons = inv.is_whitelist_eligible(on=date(2026,6,1))
        self.assertTrue(ok); self.assertEqual(reasons, [])
    def test_invalid_transition(self):
        inv = Investor("i","0xA","IN")
        with self.assertRaises(ValueError): inv.transition(KycStatus.VERIFIED)
    def test_rejected_can_reapply(self):
        inv = Investor("i","0xA","IN"); inv.transition(KycStatus.REJECTED)
        inv.transition(KycStatus.PENDING); self.assertEqual(inv.status, KycStatus.PENDING)
    def test_expired_and_blocked_and_accreditation(self):
        inv = verified()
        ok, r = inv.is_whitelist_eligible(on=date(2028,1,1)); self.assertFalse(ok)
        ok, r = inv.is_whitelist_eligible(on=date(2026,6,1), blocked_jurisdictions={"in-ka"})
        self.assertFalse(ok)
        ok, r = inv.is_whitelist_eligible(on=date(2026,6,1), require_accredited=True)
        self.assertFalse(ok)
    def test_sanctions_flag_blocks(self):
        inv = verified(sanctions_flag=True)
        self.assertFalse(inv.is_whitelist_eligible(on=date(2026,6,1))[0])
    def test_registry_batch_and_duplicates(self):
        reg = InvestorRegistry(blocked_jurisdictions={"XX"})
        reg.add(verified()); reg.add(verified(investor_id="i2", wallet="0xB", jurisdiction="XX"))
        batch = reg.whitelist_batch(on=date(2026,6,1))
        self.assertEqual(batch["eligible_wallets"], ["0xA"]); self.assertIn("i2", batch["excluded"])
        with self.assertRaises(ValueError): reg.add(verified(investor_id="i3", wallet="0xa"))
        self.assertEqual(reg.stats()["total"], 2)
    def test_expiring_soon(self):
        reg = InvestorRegistry(); reg.add(verified())
        self.assertEqual(reg.expiring_soon(30, on=date(2026,12,15)), ["i1"])

class TestCompliance(unittest.TestCase):
    def setUp(self):
        self.a = HolderState("0xA", True, balance=100, jurisdiction="IN-KA")
        self.b = HolderState("0xB", True, balance=0, jurisdiction="AE-DU")
        self.policy = TransferPolicy(total_supply=1000, max_holding_pct=20, max_holders=10, current_holder_count=5)
    def test_allowed(self):
        self.assertTrue(check_transfer(self.a, self.b, 10, self.policy).allowed)
    def test_lockup_freeze_whitelist_pause(self):
        self.a.lockup_until = date(2027,1,1)
        r = check_transfer(self.a, self.b, 10, self.policy, on=date(2026,6,1))
        self.assertFalse(r.allowed); self.assertTrue(any("locked" in v for v in r.violations))
        self.b.whitelisted = False; self.b.frozen = True
        r = check_transfer(self.a, self.b, 10, TransferPolicy(paused=True))
        self.assertGreaterEqual(len(r.violations), 3)
    def test_caps_and_balance_and_holders(self):
        r = check_transfer(self.a, self.b, 500, self.policy)
        self.assertFalse(r.allowed)
        p = TransferPolicy(max_holders=5, current_holder_count=5)
        self.assertFalse(check_transfer(self.a, self.b, 10, p).allowed)
    def test_mint_cap(self):
        self.assertFalse(check_mint(self.b, 100, TransferPolicy(total_supply=950), max_supply=1000).allowed)
        self.assertTrue(check_mint(self.b, 50, TransferPolicy(total_supply=950), max_supply=1000).allowed)

class TestReports(unittest.TestCase):
    def setUp(self):
        self.assets = [AssetEconomics(500_000,10_000,36_000,6_000,3.0,name="Flat"),
                       AssetEconomics(250_000,5_000,20_000,3_000,name="Pool")]
    def test_full_report_and_markdown(self):
        report = full_report(self.assets)
        self.assertEqual(report["portfolio"]["asset_count"], 2)
        md = to_markdown(report); self.assertIn("Flat", md); self.assertIn("not financial advice", md)
    def test_investor_report(self):
        r = investor_report(self.assets[0], 100)
        self.assertAlmostEqual(r["expected_annual_income"], 300.0)
        self.assertAlmostEqual(r["ownership_pct"], 1.0)
    def test_csv(self):
        self.assertTrue(cashflows_csv(self.assets[0], 3).startswith("year,"))

if __name__ == "__main__":
    unittest.main()
