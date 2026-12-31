# RWA Tokenisation Kit

**Fractional real-world asset tokenisation for fintech and Web3 teams — compliance-aware contracts plus the off-chain investor, valuation and dividend layer.**

A complete, readable toolkit for fractional real-world asset (RWA)
tokenisation: compliance-aware token + asset registry + dividend
distributor in Solidity, and a tested Python application for investor
onboarding/KYC, transfer compliance, valuation, dividends and reporting.

> ⚠️ **Unaudited, testnet/educational use only.** Contracts have not been
> security-audited and must not hold real assets or investor funds.
> Tokenising real assets usually creates a regulated security — get legal
> advice for your jurisdiction before issuing anything. All example/demo
> data is illustrative and labelled as such; no real assets, investors,
> users or returns are claimed.

## Problem

Tokenising a rental flat or warehouse is not just deploying an ERC-20.
Issuers need KYC-gated transfers, freeze/lockup controls, a registry that
keeps valuations and document hashes auditable, dividend epochs, and the
off-chain maths (NAV, yield, withholding) to run it — usually scattered
across spreadsheets and unaudited snippets. This kit puts those pieces in
one readable, tested codebase with the compliance rules enforced inside
the token's transfer path, not bolted on in a UI.

## Features

**Solidity (no external dependencies, `^0.8.20`)**
- `RWAToken.sol` — whitelist-only ERC-20 style token: batch KYC whitelisting,
  per-account freeze + lockups, global pause, separate compliance-officer
  role, optional shrinking-only supply cap, two-step ownership, allowance
  increase/decrease, `canTransfer` pre-flight reason codes, logged
  forced transfer for court-order/lost-wallet recovery.
- `AssetRegistry.sol` — registrar-managed assets with valuation history,
  document-hash updates, token linking, deactivate/reactivate, stale-NAV
  age view, pagination, pause, two-step ownership.
- `DividendDistributor.sol` — epoch-based pro-rata income payouts in a
  payout token, claim deadline, unclaimed reclaim, pause + reentrancy guard.
  Known limitation (documented in-contract): claims use balance at claim
  time vs supply snapshot, so production needs snapshots/merkle claims.

**Python (stdlib only, Python 3.10+)**
- `src/rwa_calculator.py` — NAV, gross/net yield, occupancy-adjusted NOI,
  expense ratio, break-even occupancy, DSCR, cap-rate valuation, cashflow
  schedules, IRR, sensitivity grids, dividend distribution with withholding
  and dust reconciliation, NAV history statistics, portfolio summary/HHI.
- `src/investors.py` — KYC onboarding state machine (pending → documents →
  verified/rejected/expired/suspended), eligibility checks (expiry,
  sanctions flag, blocked jurisdictions, accreditation), whitelist-batch
  generation for `setWhitelistedBatch`, expiry reminders, registry stats.
- `src/compliance.py` — transfer/mint pre-flight checks: pause, whitelist,
  freeze, lockup, jurisdiction, min/max holding, holder cap, supply cap —
  returns every violation, not just the first.
- `src/reports.py` — asset/investor/portfolio reports as dict, Markdown,
  JSON and CSV cashflow export.
- `src/cli.py` — `demo`, `value`, `dividend`, `report` subcommands.

## Quickstart

```bash
git clone https://github.com/arun23133/rwa-tokenisation-kit.git
cd rwa-tokenisation-kit
python3 -m src.cli demo
python3 -m src.cli value --asset-value 500000 --tokens 10000 --income 36000 --expenses 6000
python3 -m src.cli dividend --amount 2500 --holding alice:100 --holding bob:300
python3 -m src.cli report --format markdown
python3 examples/example_valuation.py
python3 -m unittest discover -s tests -v
```

Contracts: compile `contracts/*.sol` with Solidity `^0.8.20` in Remix,
Foundry or Hardhat and deploy to a **testnet** (e.g. Sepolia). Deploy order:
`AssetRegistry`, `RWAToken`, register asset, whitelist investors, mint;
optionally `DividendDistributor(rwaToken, payoutToken)` for income epochs.
Contracts compile cleanly with solc 0.8.26 (optimizer enabled, no warnings);
that is a compile check, not an audit.

## Architecture

```
off-chain: SPV/legal title, appraisal, KYC provider
     │ whitelist batch            ┌──────────────────────────────┐
     ├───────────────────────────▶│ RWAToken (per asset)         │
     │                            │ whitelist/freeze/lockup/pause│
src/investors.py  (KYC states)    └──────────────┬───────────────┘
src/compliance.py (pre-flight)                   │ balance/supply
src/rwa_calculator.py (NAV/yield/dividends)      ▼
src/reports.py + src/cli.py        DividendDistributor (epochs)
AssetRegistry: assetId → valuation history, doc hash, jurisdiction, token
```

Full flow: [docs/tokenisation-flow.md](docs/tokenisation-flow.md).

Design choices: one token per asset (clear liability boundary), compliance
inside `_transfer` so no path bypasses it, valuations timestamped so stale
NAV is visible, legal truth kept off-chain where law — not code — decides.

## Limitations (honest)

- Contracts are **unaudited** (compile-checked with solc 0.8.26,
  optimizer on) — test on a testnet and get an audit before any real use.
- `DividendDistributor` claims use balance at claim time rather than a
  supply snapshot (documented in-contract); production needs
  snapshots/merkle claims.
- KYC, legal title, appraisal and jurisdiction rules live off-chain by
  design — the Python registry models states and eligibility, it does not
  verify identity documents or provide legal advice.
- Example assets/investors are illustrative demo data; no real assets,
  investors or returns are claimed.

## Roadmap

- [ ] Foundry test suite + balance-snapshot dividend claims
- [ ] EIP-3643 (T-REX) identity-claims comparison
- [ ] Valuation oracle adapter interface
- [ ] Persistence layer (SQLite) for investor registry

## Contributing

Keep the no-external-dependencies rule, add tests for calculator/compliance
changes, never present unaudited code as production-ready.

## License

MIT — see [LICENSE](LICENSE).
