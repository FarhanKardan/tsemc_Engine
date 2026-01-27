# PROTECTIVE_PUT — Strategy Spec

## StrategyType

- `PROTECTIVE_PUT`

## Summary

- Buy the underlying and buy a put for downside protection.

## Legs (same expiry)

- BUY `UNDERLYING` (execution proxy: `CLOSE`)
- BUY `PUT(K)` @ Ask

## Computations (per 1 underlying unit)

Let:
- \(S_0\) = underlying price (CLOSE proxy)
- \(P_{ask}\) = put ask

- `net_debit = S0 + P_ask`
- `max_profit = inf`
- `max_loss = net_debit - K`
- `break_even = S0 + P_ask`

## Yield / Margin

- `ytm` / `annualized_yield`: skipped for now
- Margin: computed centrally from SELL option legs (none here; margin will be 0)


