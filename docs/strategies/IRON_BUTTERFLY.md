# IRON_BUTTERFLY — Strategy Spec

## StrategyType

- `IRON_BUTTERFLY`

## Summary

- Defined-risk credit strategy with same-strike shorts (ATM center).

## Strikes / Constraint

- \(K_1 < K_2 < K_3\)
- Require \(K_1 < S_0 < K_3\)
- Choose \(K_2\) as closest-to-\(S_0\) strike (center).

## Legs (same expiry)

- BUY PUT(\(K_1\)) @ Ask
- SELL PUT(\(K_2\)) @ Bid
- SELL CALL(\(K_2\)) @ Bid
- BUY CALL(\(K_3\)) @ Ask

## Computations (per 1 underlying unit)

- `net_credit = (P2_bid + C2_bid) - (P1_ask + C3_ask)`
- `max_profit = net_credit`
- `max_loss = max(K2-K1, K3-K2) - net_credit`
- `break_even_lower = K2 - net_credit`
- `break_even_upper = K2 + net_credit`

## Yield / Margin

- `ytm` / `annualized_yield`: skipped for now
- Margin: computed centrally from SELL option legs


