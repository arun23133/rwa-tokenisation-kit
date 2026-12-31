# Tokenisation flow

How an asset moves from the real world into `RWAToken` + `AssetRegistry`.
The contracts are only step 4 — steps 1–3 and 5 are legal/operational and
are where most real projects succeed or fail.

## 1. Structure the asset (off-chain, legal)
- Place the asset in a special-purpose vehicle (SPV) or trust so token
  holders have a defined legal claim. A token alone confers no property
  rights.
- Confirm whether the token is a security in each target jurisdiction
  (e.g. Howey analysis in the US, MiCA / national law in the EU, SEBI
  rules in India) and obtain licences or exemptions before any sale.

## 2. Value and document it
- Independent appraisal; store title/appraisal documents off-chain
  (e.g. IPFS) and keep only their hash on-chain.
- Decide token supply: `tokens = asset_value / target_price_per_token`.
  Use `src/rwa_calculator.py` to model yield at different supplies.

## 3. Onboard investors (KYC/AML)
- Verify identity and eligibility off-chain with a KYC provider.
- Only then call `RWAToken.setWhitelistedBatch(...)`. Transfers between
  non-whitelisted addresses revert, which keeps secondary trading inside
  the verified set.

## 4. Issue on-chain
1. Deploy `AssetRegistry`; `registerAsset(...)` with the document hash,
   jurisdiction and valuation.
2. Deploy `RWAToken` (name/symbol per asset, e.g. "Belagavi Flat 4B" / "BF4B").
3. `mint(...)` to whitelisted investors as they subscribe.
4. Link the token address in the registry record.

## 5. Operate
- **Income:** collect rent off-chain, distribute pro-rata. Use
  `src/rwa_calculator.distribute_dividend` for the off-chain split
  (withholding, dust reconciliation) and/or `DividendDistributor` epochs
  on-chain. Note the distributor's claim-time-balance limitation.
- **Revaluation:** call `AssetRegistry.updateValuation(...)` after each
  appraisal so NAV references stay fresh.
- **Incidents:** `setFrozen(account, true)` for a compromised/lost wallet
  (after legal process), `pause()` to halt all transfers in an emergency.
- **Exit:** on asset sale, redeem holders and `burn(...)` their tokens,
  then `deactivateAsset(...)` in the registry.

## Honest limitations
- Contracts are unaudited and intended for testnets/education.
- The registry records registrar claims; it cannot verify title.
- No valuation oracle or secondary-market logic is included. The dividend
  distributor uses balance at claim time vs a supply snapshot (documented
  in-contract); production needs balance snapshots / merkle claims.
- KYC in `src/investors.py` records outcomes only — a licensed KYC/AML
  provider must perform actual identity verification.
