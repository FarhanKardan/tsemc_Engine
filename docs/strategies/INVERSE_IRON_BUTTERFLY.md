# INVERSE_IRON_BUTTERFLY — Strategy Spec

## StrategyType

- `INVERSE_IRON_BUTTERFLY`

## Summary

- Defined-risk debit structure (long-vol around a center strike).

## Strikes / Constraint

- \(K_1 < K_2 < K_3\)
- Require \(K_1 < S_0 < K_3\)
- Choose \(K_2\) as closest-to-\(S_0\) strike (center).

## Legs (same expiry)

- SELL PUT(\(K_1\)) @ Bid
- BUY PUT(\(K_2\)) @ Ask
- BUY CALL(\(K_2\)) @ Ask
- SELL CALL(\(K_3\)) @ Bid

## Computations (per 1 underlying unit)

- `net_debit = (P2_ask - P1_bid) + (C2_ask - C3_bid)`
- `max_loss = net_debit`
- `max_profit = max(K2-K1, K3-K2) - net_debit`
- `break_even_lower = K2 - net_debit`
- `break_even_upper = K2 + net_debit`

## Yield / Margin

- `ytm` / `annualized_yield`: skipped for now
- Margin: computed centrally from SELL option legs


