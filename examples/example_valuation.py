"""Example: fractional rental property + dividend + report (demo data).
Run from repo root: python3 examples/example_valuation.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from src.rwa_calculator import (AssetEconomics, distribute_dividend,  # noqa: E402
    investor_annual_income, monthly_distribution_per_token, net_yield_pct,
    price_per_token, tokens_for_budget, total_return_pct)
from src.reports import investor_report  # noqa: E402

if __name__ == "__main__":
    print("DEMO DATA - illustrative only.\n")
    flat = AssetEconomics(500_000, 10_000, 36_000, 6_000, 3.0, name="Demo rental flat")
    print(f"Price per token (NAV):   ${price_per_token(flat):,.2f}")
    print(f"Net yield:               {net_yield_pct(flat):.2f}% / year")
    print(f"Monthly per token:       ${monthly_distribution_per_token(flat):.4f}")
    print(f"$1,000 buys:             {tokens_for_budget(flat, 1_000):.2f} tokens")
    print(f"Income on 20 tokens:     ${investor_annual_income(flat, 20):,.2f} / year")
    print(f"5-year total return:     {total_return_pct(flat, 5):.2f}% (income + growth)")
    print("Investor report (100 tokens):", investor_report(flat, 100))
    div = distribute_dividend(2_500, {"alice": 100, "bob": 300}, withholding_pct=10)
    print("Dividend:", [(p.holder, p.gross, p.net) for p in div["payouts"]])
