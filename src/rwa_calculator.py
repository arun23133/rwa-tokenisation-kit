"""Valuation, yield, distribution and portfolio maths for fractional RWAs.

Pure standard-library Python. Money values are plain floats in the caller's
chosen currency; no FX conversion, not financial advice.
"""
from __future__ import annotations
import logging, math, statistics
from dataclasses import dataclass, field, replace
from datetime import date
logger = logging.getLogger(__name__)

def _finite(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)

@dataclass
class AssetEconomics:
    """One tokenised income-producing asset."""
    asset_value: float
    total_tokens: float
    annual_gross_income: float
    annual_expenses: float = 0.0
    annual_appreciation_pct: float = 0.0
    occupancy_pct: float = 100.0
    debt_service_annual: float = 0.0
    name: str = "asset"
    def __post_init__(self):
        for f in ("asset_value","total_tokens","annual_gross_income","annual_expenses",
                  "annual_appreciation_pct","occupancy_pct","debt_service_annual"):
            setattr(self, f, _finite(f, getattr(self, f)))
        if self.asset_value <= 0: raise ValueError("asset_value must be positive")
        if self.total_tokens <= 0: raise ValueError("total_tokens must be positive")
        if min(self.annual_gross_income, self.annual_expenses, self.debt_service_annual) < 0:
            raise ValueError("income, expenses and debt service cannot be negative")
        if not 0 <= self.occupancy_pct <= 100: raise ValueError("occupancy_pct must be between 0 and 100")
        if self.annual_appreciation_pct <= -100: raise ValueError("annual_appreciation_pct must be greater than -100")

def price_per_token(e): return e.asset_value / e.total_tokens
def effective_gross_income(e): return e.annual_gross_income * e.occupancy_pct / 100
def annual_net_income(e): return effective_gross_income(e) - e.annual_expenses
def net_yield_pct(e): return annual_net_income(e) / e.asset_value * 100
def gross_yield_pct(e): return effective_gross_income(e) / e.asset_value * 100
def expense_ratio_pct(e):
    g = effective_gross_income(e); return e.annual_expenses / g * 100 if g else 0.0
def monthly_distribution_per_token(e): return annual_net_income(e) / 12 / e.total_tokens
def investor_annual_income(e, tokens_held):
    tokens_held = _finite("tokens_held", tokens_held)
    if tokens_held < 0: raise ValueError("tokens_held cannot be negative")
    if tokens_held > e.total_tokens: raise ValueError("tokens_held exceeds total token supply")
    return annual_net_income(e) * tokens_held / e.total_tokens
def projected_value(e, years):
    years = _finite("years", years)
    if years < 0: raise ValueError("years cannot be negative")
    return e.asset_value * (1 + e.annual_appreciation_pct/100) ** years
def total_return_pct(e, years):
    years = _finite("years", years)
    if years < 0: raise ValueError("years cannot be negative")
    return (annual_net_income(e)*years + projected_value(e, years) - e.asset_value) / e.asset_value * 100
def tokens_for_budget(e, budget):
    budget = _finite("budget", budget)
    if budget < 0: raise ValueError("budget cannot be negative")
    return budget / price_per_token(e)
def break_even_occupancy_pct(e):
    return None if e.annual_gross_income == 0 else e.annual_expenses / e.annual_gross_income * 100
def debt_service_coverage_ratio(e):
    return None if e.debt_service_annual == 0 else annual_net_income(e) / e.debt_service_annual
def value_by_cap_rate(noi, cap_rate_pct):
    noi, cap_rate_pct = _finite("noi", noi), _finite("cap_rate_pct", cap_rate_pct)
    if cap_rate_pct <= 0: raise ValueError("cap_rate_pct must be positive")
    return noi / (cap_rate_pct/100)

def cashflow_schedule(e, years, income_growth_pct=0.0, expense_growth_pct=0.0):
    if not isinstance(years, int) or isinstance(years, bool) or not 1 <= years <= 100:
        raise ValueError("years must be an integer between 1 and 100")
    for _n, _v in (("income_growth_pct", income_growth_pct), ("expense_growth_pct", expense_growth_pct)):
        if _finite(_n, _v) <= -100:
            raise ValueError(f"{_n} must be greater than -100")
    rows = []
    for y in range(1, years+1):
        gross = effective_gross_income(e) * (1+income_growth_pct/100)**(y-1)
        exp = e.annual_expenses * (1+expense_growth_pct/100)**(y-1)
        value = projected_value(e, y)
        rows.append({"year": y, "gross_income": round(gross,2), "expenses": round(exp,2),
                     "noi": round(gross-exp,2), "asset_value": round(value,2),
                     "nav_per_token": round(value/e.total_tokens,6)})
    return rows

def irr_pct(cashflows, lo=-0.99, hi=10.0):
    """IRR (%) of cashflows[0] at t=0, by bisection."""
    cashflows = [_finite("cashflow", c) for c in cashflows]
    if len(cashflows) < 2 or all(c == 0 for c in cashflows):
        raise ValueError("need at least two cashflows, not all zero")
    def npv(r): return sum(cf/(1+r)**t for t, cf in enumerate(cashflows))
    flo, fhi = npv(lo), npv(hi)
    if flo * fhi > 0: raise ValueError("no IRR in search range (cashflows lack a sign change)")
    for _ in range(200):
        mid = (lo+hi)/2
        if flo * npv(mid) <= 0: hi = mid
        else: lo, flo = mid, npv(mid)
    return round((lo+hi)/2*100, 6)

def sensitivity(e, occupancy_values=(70,80,90,100), appreciation_values=(-2,0,3,5)):
    rows = []
    for occ in occupancy_values:
        for appr in appreciation_values:
            s = replace(e, occupancy_pct=float(occ), annual_appreciation_pct=float(appr))
            rows.append({"occupancy_pct": occ, "appreciation_pct": appr,
                         "net_yield_pct": round(net_yield_pct(s),4),
                         "total_return_5y_pct": round(total_return_pct(s,5),4)})
    return rows

@dataclass
class DividendPayout:
    holder: str; tokens: float; gross: float; withholding: float; net: float

def distribute_dividend(total_amount, holdings, withholding_pct=0.0, min_payout=0.0):
    """Pro-rata split; dust/sub-minimum amounts reported as undistributed."""
    total_amount = _finite("total_amount", total_amount)
    if total_amount < 0: raise ValueError("total_amount cannot be negative")
    if not holdings: raise ValueError("holdings cannot be empty")
    withholding_pct = _finite("withholding_pct", withholding_pct)
    min_payout = _finite("min_payout", min_payout)
    if not 0 <= withholding_pct <= 100: raise ValueError("withholding_pct must be between 0 and 100")
    if min_payout < 0: raise ValueError("min_payout cannot be negative")
    for h, t in holdings.items():
        if not str(h).strip() or _finite("tokens", t) < 0:
            raise ValueError("holder names must be non-empty and tokens non-negative")
    supply = sum(holdings.values())
    if supply <= 0: raise ValueError("total holdings must be positive")
    payouts = []
    eligible_exact = 0.0
    for holder in sorted(holdings, key=str):
        gross = total_amount * holdings[holder] / supply
        if gross < min_payout: continue
        eligible_exact += gross
        gross_r = round(gross, 2); wh = round(gross_r*withholding_pct/100, 2)
        payouts.append(DividendPayout(holder, float(holdings[holder]), gross_r, wh, round(gross_r-wh,2)))
    if payouts:
        # Reconcile rounding dust (can be negative, e.g. 2.00 split 3 ways
        # rounds to 0.67 x3 = 2.01) on the largest payout so the paid gross
        # never exceeds the eligible amount.
        diff = round(round(eligible_exact, 2) - sum(p.gross for p in payouts), 2)
        if diff:
            largest = max(payouts, key=lambda p: (p.gross, str(p.holder)))
            largest.gross = round(largest.gross + diff, 2)
            largest.withholding = round(largest.gross * withholding_pct / 100, 2)
            largest.net = round(largest.gross - largest.withholding, 2)
    paid = round(sum(p.gross for p in payouts), 2)
    logger.info("dividend %.2f to %d holders, undistributed %.2f", total_amount, len(payouts), total_amount-paid)
    return {"payouts": payouts, "total_amount": total_amount, "paid_gross": paid,
            "undistributed": round(total_amount-paid,2), "per_token": total_amount/supply}

@dataclass
class NavPoint:
    on: date; asset_value: float; total_tokens: float
    def __post_init__(self):
        self.asset_value = _finite("asset_value", self.asset_value)
        self.total_tokens = _finite("total_tokens", self.total_tokens)
        if self.asset_value <= 0 or self.total_tokens <= 0:
            raise ValueError("asset_value and total_tokens must be positive")
    @property
    def nav(self): return self.asset_value / self.total_tokens

@dataclass
class NavHistory:
    points: list = field(default_factory=list)
    def add(self, on, asset_value, total_tokens):
        if self.points and on <= self.points[-1].on:
            raise ValueError("NAV points must be added in chronological order")
        p = NavPoint(on, float(asset_value), float(total_tokens)); self.points.append(p); return p
    def summary(self):
        if not self.points: raise ValueError("no NAV points recorded")
        navs = [p.nav for p in self.points]
        days = (self.points[-1].on - self.points[0].on).days
        rets = [(b/a-1)*100 for a,b in zip(navs, navs[1:])]
        return {"points": len(navs), "first_nav": round(navs[0],6), "latest_nav": round(navs[-1],6),
                "min_nav": round(min(navs),6), "max_nav": round(max(navs),6),
                "total_change_pct": round((navs[-1]/navs[0]-1)*100 if len(navs)>1 else 0.0,4),
                "annualised_change_pct": round(((navs[-1]/navs[0])**(365/days)-1)*100 if days>0 else 0.0,4),
                "period_return_stdev_pct": round(statistics.pstdev(rets),4) if len(rets)>1 else 0.0,
                "span_days": days}

def portfolio_summary(assets):
    if not assets: raise ValueError("assets cannot be empty")
    total_value = sum(a.asset_value for a in assets); total_noi = sum(annual_net_income(a) for a in assets)
    weights = [a.asset_value/total_value for a in assets]
    return {"asset_count": len(assets), "total_value": round(total_value,2),
            "total_noi": round(total_noi,2), "blended_yield_pct": round(total_noi/total_value*100,4),
            "largest_weight_pct": round(max(weights)*100,2),
            "concentration_hhi": round(sum(w*w for w in weights),4),
            "assets": [{"name": a.name, "value": a.asset_value,
                        "weight_pct": round(a.asset_value/total_value*100,2),
                        "net_yield_pct": round(net_yield_pct(a),4),
                        "nav_per_token": round(price_per_token(a),6)} for a in assets]}
