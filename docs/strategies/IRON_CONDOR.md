# IRON_CONDOR — Strategy Spec

## StrategyType

- `IRON_CONDOR`

## Summary

- Defined-risk credit strategy: sell inner strikes around spot, buy wings.

## Strikes / Constraint

- \(K_1 < K_2 < S_0 < K_3 < K_4\)

## Legs (same expiry)

- BUY PUT(\(K_1\)) @ Ask
- SELL PUT(\(K_2\)) @ Bid
- SELL CALL(\(K_3\)) @ Bid
- BUY CALL(\(K_4\)) @ Ask

## Computations (per 1 underlying unit)

- `net_credit = (P2_bid + C3_bid) - (P1_ask + C4_ask)`
- `max_profit = net_credit`
- `max_loss = max(K2-K1, K4-K3) - net_credit`
- `break_even_lower = K2 - net_credit`
- `break_even_upper = K3 + net_credit`

## Yield / Margin

- `ytm` / `annualized_yield`: skipped for now
- Margin: computed centrally from SELL option legs


