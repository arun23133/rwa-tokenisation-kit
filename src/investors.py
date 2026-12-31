"""Investor onboarding / KYC whitelist logic (off-chain model).

This models the workflow that feeds RWAToken.setWhitelistedBatch. It does
NOT perform real identity verification - a licensed KYC/AML provider must
do that; here we record outcomes and enforce state transitions.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum

logger = logging.getLogger(__name__)


class KycStatus(str, Enum):
    PENDING = "pending"
    DOCUMENTS_SUBMITTED = "documents_submitted"
    VERIFIED = "verified"
    REJECTED = "rejected"
    EXPIRED = "expired"
    SUSPENDED = "suspended"


_ALLOWED = {
    KycStatus.PENDING: {KycStatus.DOCUMENTS_SUBMITTED, KycStatus.REJECTED},
    KycStatus.DOCUMENTS_SUBMITTED: {KycStatus.VERIFIED, KycStatus.REJECTED},
    KycStatus.VERIFIED: {KycStatus.EXPIRED, KycStatus.SUSPENDED},
    KycStatus.EXPIRED: {KycStatus.DOCUMENTS_SUBMITTED, KycStatus.SUSPENDED},
    KycStatus.SUSPENDED: {KycStatus.VERIFIED, KycStatus.REJECTED},
    KycStatus.REJECTED: {KycStatus.PENDING},  # re-application
}


@dataclass
class Investor:
    investor_id: str
    wallet: str
    jurisdiction: str
    accredited: bool = False
    status: KycStatus = KycStatus.PENDING
    verified_on: date | None = None
    kyc_valid_days: int = 365
    sanctions_flag: bool = False
    history: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.investor_id.strip() or not self.wallet.strip():
            raise ValueError("investor_id and wallet are required")
        if not self.jurisdiction.strip():
            raise ValueError("jurisdiction is required")
        if self.kyc_valid_days <= 0:
            raise ValueError("kyc_valid_days must be positive")

    def transition(self, to: KycStatus, on: date | None = None, note: str = "") -> None:
        if to not in _ALLOWED[self.status]:
            raise ValueError(f"invalid KYC transition {self.status.value} -> {to.value}")
        self.history.append(f"{(on or date.today()).isoformat()} {self.status.value}->{to.value} {note}".strip())
        self.status = to
        if to is KycStatus.VERIFIED:
            self.verified_on = on or date.today()
        logger.info("investor %s KYC -> %s", self.investor_id, to.value)

    def kyc_expires_on(self) -> date | None:
        return self.verified_on + timedelta(days=self.kyc_valid_days) if self.verified_on else None

    def is_whitelist_eligible(self, on: date | None = None,
                              blocked_jurisdictions: frozenset[str] = frozenset(),
                              require_accredited: bool = False) -> tuple[bool, list[str]]:
        on = on or date.today()
        reasons: list[str] = []
        if self.status is not KycStatus.VERIFIED:
            reasons.append(f"KYC status is {self.status.value}, not verified")
        if self.sanctions_flag:
            reasons.append("sanctions/PEP flag set - manual review required")
        if self.jurisdiction.upper() in {j.upper() for j in blocked_jurisdictions}:
            reasons.append(f"jurisdiction {self.jurisdiction} is blocked for this offering")
        if require_accredited and not self.accredited:
            reasons.append("offering requires accredited investors")
        exp = self.kyc_expires_on()
        if exp and on > exp:
            reasons.append(f"KYC expired on {exp.isoformat()}")
        return (not reasons, reasons)


class InvestorRegistry:
    """In-memory registry; persist via your own DB in production."""

    def __init__(self, blocked_jurisdictions=(), require_accredited: bool = False):
        self._by_id: dict[str, Investor] = {}
        self.blocked = frozenset(blocked_jurisdictions)
        self.require_accredited = require_accredited

    def add(self, investor: Investor) -> Investor:
        if investor.investor_id in self._by_id:
            raise ValueError(f"duplicate investor_id {investor.investor_id}")
        if any(i.wallet.lower() == investor.wallet.lower() for i in self._by_id.values()):
            raise ValueError("wallet already registered to another investor")
        self._by_id[investor.investor_id] = investor
        return investor

    def get(self, investor_id: str) -> Investor:
        try:
            return self._by_id[investor_id]
        except KeyError:
            raise KeyError(f"unknown investor {investor_id}") from None

    def whitelist_batch(self, on: date | None = None) -> dict:
        """Wallets safe to pass to setWhitelistedBatch, plus who was excluded why."""
        eligible, excluded = [], {}
        for inv in self._by_id.values():
            ok, reasons = inv.is_whitelist_eligible(on, self.blocked, self.require_accredited)
            if ok:
                eligible.append(inv.wallet)
            else:
                excluded[inv.investor_id] = reasons
        return {"eligible_wallets": sorted(eligible), "excluded": excluded}

    def expiring_soon(self, within_days: int = 30, on: date | None = None) -> list[str]:
        if within_days < 0: raise ValueError("within_days cannot be negative")
        on = on or date.today()
        out = []
        for inv in self._by_id.values():
            exp = inv.kyc_expires_on()
            if inv.status is KycStatus.VERIFIED and exp and on <= exp <= on + timedelta(days=within_days):
                out.append(inv.investor_id)
        return sorted(out)

    def stats(self) -> dict:
        counts: dict[str, int] = {}
        for inv in self._by_id.values():
            counts[inv.status.value] = counts.get(inv.status.value, 0) + 1
        return {"total": len(self._by_id), "by_status": counts,
                "accredited": sum(1 for i in self._by_id.values() if i.accredited)}
