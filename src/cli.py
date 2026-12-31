"""CLI for rwa-tokenisation-kit.

Examples (repo root):
  python3 -m src.cli demo
  python3 -m src.cli value --asset-value 500000 --tokens 10000 --income 36000 --expenses 6000
  python3 -m src.cli dividend --amount 2500 --holding alice:100 --holding bob:300
  python3 -m src.cli report --format markdown
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date

from src.compliance import HolderState, TransferPolicy, check_transfer
from src.investors import Investor, InvestorRegistry, KycStatus
from src.reports import cashflows_csv, full_report, to_json, to_markdown
from src.rwa_calculator import (AssetEconomics, NavHistory, distribute_dividend,
                                monthly_distribution_per_token, net_yield_pct,
                                price_per_token, sensitivity, tokens_for_budget,
                                total_return_pct)


def demo_assets() -> list[AssetEconomics]:
    """Clearly-labelled illustrative demo data, not real assets."""
    return [
        AssetEconomics(500_000, 10_000, 36_000, 6_000, 3.0, name="Demo rental flat"),
        AssetEconomics(1_200_000, 24_000, 96_000, 18_000, 2.0, occupancy_pct=92,
                       name="Demo warehouse unit"),
        AssetEconomics(250_000, 5_000, 20_000, 3_000, 1.5, occupancy_pct=88,
                       name="Demo invoice pool"),
    ]


def _asset(args) -> AssetEconomics:
    return AssetEconomics(args.asset_value, args.tokens, args.income, args.expenses,
                          args.appreciation, occupancy_pct=args.occupancy, name=args.name)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RWA tokenisation toolkit (demo data labelled).")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo", help="full demo: valuation, KYC, compliance, dividend, report")
    v = sub.add_parser("value", help="value one asset")
    v.add_argument("--name", default="asset"); v.add_argument("--asset-value", type=float, required=True)
    v.add_argument("--tokens", type=float, required=True); v.add_argument("--income", type=float, required=True)
    v.add_argument("--expenses", type=float, default=0); v.add_argument("--appreciation", type=float, default=0)
    v.add_argument("--occupancy", type=float, default=100); v.add_argument("--budget", type=float, default=1000)
    d = sub.add_parser("dividend", help="pro-rata dividend split")
    d.add_argument("--amount", type=float, required=True)
    d.add_argument("--holding", action="append", required=True, help="holder:tokens (repeat)")
    d.add_argument("--withholding-pct", type=float, default=0)
    r = sub.add_parser("report", help="demo portfolio report")
    r.add_argument("--format", choices=["markdown", "json", "csv"], default="markdown")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s %(message)s")
    try:
        if args.cmd == "value":
            e = _asset(args)
            print(json.dumps({"name": e.name, "nav_per_token": price_per_token(e),
                              "net_yield_pct": round(net_yield_pct(e), 4),
                              "monthly_per_token": monthly_distribution_per_token(e),
                              "tokens_for_budget": tokens_for_budget(e, args.budget),
                              "total_return_5y_pct": round(total_return_pct(e, 5), 4),
                              "sensitivity": sensitivity(e)}, indent=2))
        elif args.cmd == "dividend":
            holdings = {}
            for item in args.holding:
                holder, _, tokens = item.partition(":")
                if not holder or not tokens:
                    raise ValueError(f"holding must be holder:tokens, got {item!r}")
                if holder in holdings:
                    raise ValueError(f"duplicate holding for {holder!r}; combine them into one --holding")
                holdings[holder] = float(tokens)
            result = distribute_dividend(args.amount, holdings, args.withholding_pct)
            for p in result["payouts"]:
                print(f"{p.holder}: gross {p.gross:,.2f} withholding {p.withholding:,.2f} net {p.net:,.2f}")
            print(f"Undistributed (dust/minimum): {result['undistributed']:,.2f}")
        elif args.cmd == "report":
            assets = demo_assets()
            if args.format == "csv":
                print(cashflows_csv(assets[0]), end="")
            elif args.format == "json":
                print(to_json(full_report(assets)))
            else:
                print(to_markdown(full_report(assets)), end="")
        else:  # demo
            assets = demo_assets()
            nav = NavHistory()
            nav.add(date(2026, 1, 1), 480_000, 10_000)
            nav.add(date(2026, 7, 1), 500_000, 10_000)
            registry = InvestorRegistry(blocked_jurisdictions={"XX"})
            for inv, verify in [(Investor("inv-1", "0xDemoAlice", "IN-KA", accredited=True), True),
                                (Investor("inv-2", "0xDemoBob", "AE-DU"), True),
                                (Investor("inv-3", "0xDemoEve", "XX"), True)]:
                registry.add(inv)
                inv.transition(KycStatus.DOCUMENTS_SUBMITTED)
                if verify:
                    inv.transition(KycStatus.VERIFIED)
            print("DEMO DATA - illustrative only, not real assets or investors.\n")
            print(to_markdown(full_report(assets, nav)))
            print("KYC whitelist batch:", json.dumps(registry.whitelist_batch(), indent=2))
            result = check_transfer(
                HolderState("0xDemoAlice", True, balance=100, jurisdiction="IN-KA"),
                HolderState("0xDemoBob", True, balance=0, jurisdiction="AE-DU"),
                10, TransferPolicy(total_supply=10_000, max_holding_pct=20))
            print("Compliance check Alice->Bob 10 tokens:", result)
            div = distribute_dividend(2_500, {"alice": 100, "bob": 300}, withholding_pct=10)
            print("Dividend demo:", [(p.holder, p.net) for p in div["payouts"]],
                  "undistributed", div["undistributed"])
    except (ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
