# COVERED_CALL — Strategy Spec

## StrategyType

- `COVERED_CALL`

## Summary

- Buy the underlying and sell a call against it.
- Defined downside similar to holding the stock (offset by collected premium).

## Legs (same expiry)

- BUY `UNDERLYING` (execution proxy: `CLOSE`)
- SELL `CALL(K)` @ Bid

## Computations (per 1 underlying unit)

Let:
- \(S_0\) = underlying price (CLOSE proxy)
- \(C_{bid}\) = call bid

- `net_debit = S0 - C_bid`
- `max_profit = (K - S0) + C_bid`
- `max_loss = S0 - C_bid`
- `break_even = S0 - C_bid`

## Yield / Margin

- `ytm` / `annualized_yield`: skipped for now
- Margin: computed centrally from SELL option legs


