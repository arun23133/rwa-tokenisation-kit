"""Portfolio / investor report generation (dict, Markdown, CSV, JSON)."""
from __future__ import annotations

import csv
import io
import json

from src.rwa_calculator import (AssetEconomics, NavHistory, annual_net_income,
                                cashflow_schedule, investor_annual_income,
                                monthly_distribution_per_token, net_yield_pct,
                                portfolio_summary, price_per_token)


def asset_report(e: AssetEconomics, years: int = 5) -> dict:
    return {"name": e.name, "asset_value": e.asset_value, "total_tokens": e.total_tokens,
            "nav_per_token": round(price_per_token(e), 6),
            "net_yield_pct": round(net_yield_pct(e), 4),
            "annual_net_income": round(annual_net_income(e), 2),
            "monthly_distribution_per_token": round(monthly_distribution_per_token(e), 6),
            "occupancy_pct": e.occupancy_pct,
            "cashflow_schedule": cashflow_schedule(e, years)}


def investor_report(e: AssetEconomics, tokens_held: float) -> dict:
    income = investor_annual_income(e, tokens_held)
    invested = tokens_held * price_per_token(e)
    return {"asset": e.name, "tokens_held": tokens_held,
            "ownership_pct": round(tokens_held / e.total_tokens * 100, 4),
            "position_value_at_nav": round(invested, 2),
            "expected_annual_income": round(income, 2),
            "expected_monthly_income": round(income / 12, 2),
            "yield_on_position_pct": round(income / invested * 100, 4) if invested else 0.0}


def full_report(assets: list[AssetEconomics], nav: NavHistory | None = None) -> dict:
    report = {"portfolio": portfolio_summary(assets),
              "assets": [asset_report(a) for a in assets],
              "disclaimer": "Illustrative model output, not financial advice. "
                            "Verify valuations and income against source documents."}
    if nav is not None and nav.points:
        report["nav_history"] = nav.summary()
    return report


def to_json(report: dict) -> str:
    return json.dumps(report, indent=2, default=str)


def to_markdown(report: dict) -> str:
    p = report["portfolio"]
    lines = ["# RWA Portfolio Report", "",
             f"- Assets: {p['asset_count']}", f"- Total value: {p['total_value']:,.2f}",
             f"- Total NOI: {p['total_noi']:,.2f}",
             f"- Blended yield: {p['blended_yield_pct']:.2f}%",
             f"- Largest weight: {p['largest_weight_pct']:.2f}%", "",
             "| Asset | Value | Weight % | Yield % | NAV/token |",
             "|---|---:|---:|---:|---:|"]
    for a in p["assets"]:
        safe_name = str(a['name']).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {safe_name} | {a['value']:,.2f} | {a['weight_pct']:.2f} | "
                     f"{a['net_yield_pct']:.2f} | {a['nav_per_token']:.4f} |")
    lines += ["", f"_{report['disclaimer']}_"]
    return "\n".join(lines) + "\n"


def cashflows_csv(e: AssetEconomics, years: int = 10) -> str:
    rows = cashflow_schedule(e, years)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()
