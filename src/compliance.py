"""Transfer-restriction / compliance checks mirroring RWAToken rules,
extended with lockups, holder caps and holding limits for pre-flight
checks before submitting an on-chain transaction."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import math

def _finite(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


@dataclass
class HolderState:
    wallet: str
    whitelisted: bool = False
    frozen: bool = False
    balance: float = 0.0
    lockup_until: date | None = None
    jurisdiction: str = ""

    def __post_init__(self) -> None:
        if not str(self.wallet).strip():
            raise ValueError("wallet is required")
        self.balance = _finite("balance", self.balance)
        if self.balance < 0:
            raise ValueError("balance cannot be negative")


@dataclass
class TransferPolicy:
    paused: bool = False
    max_holders: int | None = None
    min_holding: float = 0.0        # recipient balance after transfer (0 = off)
    max_holding_pct: float | None = None  # % of supply one wallet may hold
    blocked_jurisdictions: frozenset[str] = frozenset()
    total_supply: float = 0.0
    current_holder_count: int = 0

    def __post_init__(self) -> None:
        self.min_holding = _finite("min_holding", self.min_holding)
        self.total_supply = _finite("total_supply", self.total_supply)
        if self.total_supply < 0 or self.current_holder_count < 0:
            raise ValueError("total_supply/current_holder_count cannot be negative")
        if self.max_holding_pct is not None:
            self.max_holding_pct = _finite("max_holding_pct", self.max_holding_pct)
        if self.min_holding < 0:
            raise ValueError("min_holding cannot be negative")
        if self.max_holding_pct is not None and not 0 < self.max_holding_pct <= 100:
            raise ValueError("max_holding_pct must be in (0, 100]")
        if self.max_holders is not None and self.max_holders <= 0:
            raise ValueError("max_holders must be positive")


@dataclass
class ComplianceResult:
    allowed: bool
    violations: list[str] = field(default_factory=list)


def check_transfer(sender: HolderState, recipient: HolderState, amount: float,
                   policy: TransferPolicy, on: date | None = None) -> ComplianceResult:
    on = on or date.today()
    amount = _finite("amount", amount)
    v: list[str] = []
    if amount <= 0:
        v.append("amount must be positive")
    if policy.paused:
        v.append("contract is paused")
    if sender.wallet.lower() == recipient.wallet.lower():
        v.append("sender and recipient are the same wallet")
    for label, h in (("sender", sender), ("recipient", recipient)):
        if not h.whitelisted:
            v.append(f"{label} is not KYC-whitelisted")
        if h.frozen:
            v.append(f"{label} account is frozen")
        if h.jurisdiction and h.jurisdiction.upper() in {j.upper() for j in policy.blocked_jurisdictions}:
            v.append(f"{label} jurisdiction {h.jurisdiction} is blocked")
    if sender.lockup_until and on < sender.lockup_until:
        v.append(f"sender tokens locked until {sender.lockup_until.isoformat()}")
    if amount > sender.balance:
        v.append("insufficient balance")
    new_recipient_balance = recipient.balance + amount
    if policy.min_holding and 0 < new_recipient_balance < policy.min_holding:
        v.append(f"recipient holding would be below minimum {policy.min_holding}")
    if policy.max_holding_pct and policy.total_supply > 0:
        if new_recipient_balance / policy.total_supply * 100 > policy.max_holding_pct:
            v.append(f"recipient would exceed max holding {policy.max_holding_pct}% of supply")
    is_new_holder = recipient.balance == 0 and amount > 0
    if policy.max_holders and is_new_holder and policy.current_holder_count >= policy.max_holders:
        v.append(f"max holder count {policy.max_holders} reached")
    return ComplianceResult(allowed=not v, violations=v)


def check_mint(recipient: HolderState, amount: float, policy: TransferPolicy,
               max_supply: float | None = None) -> ComplianceResult:
    amount = _finite("amount", amount)
    if max_supply is not None:
        max_supply = _finite("max_supply", max_supply)
    v: list[str] = []
    if amount <= 0:
        v.append("amount must be positive")
    if policy.paused:
        v.append("contract is paused")
    if not recipient.whitelisted:
        v.append("recipient is not KYC-whitelisted")
    if recipient.frozen:
        v.append("recipient account is frozen")
    if recipient.jurisdiction and recipient.jurisdiction.upper() in {j.upper() for j in policy.blocked_jurisdictions}:
        v.append(f"recipient jurisdiction {recipient.jurisdiction} is blocked")
    new_balance = recipient.balance + amount
    if policy.max_holding_pct and policy.total_supply > 0:
        if new_balance / policy.total_supply * 100 > policy.max_holding_pct:
            v.append(f"recipient would exceed max holding {policy.max_holding_pct}% of supply")
    if policy.max_holders and recipient.balance == 0 and amount > 0 \
            and policy.current_holder_count >= policy.max_holders:
        v.append(f"max holder count {policy.max_holders} reached")
    if max_supply is not None and policy.total_supply + amount > max_supply:
        v.append("mint would exceed max supply cap")
    return ComplianceResult(allowed=not v, violations=v)
