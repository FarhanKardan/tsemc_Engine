# System Patterns & Architecture

## High-level layout

```mermaid
flowchart LR
  TSETMC[cdn.tsetmc.com APIs]
  CLI[TsetmcClient]
  TSVC[TsetmcService]
  R[(Redis)]
  API[FastAPI main.py]
  SSCAN[StrategyScannerService]
  SF[strategy_framework]

  TSETMC --> CLI --> TSVC --> R
  API --> TSVC
  API --> SSCAN --> SF --> R
```

## Data pipelines

1. **Overview → orderbooks → option chain**: As in `docs/ARCHITECTURE.md` — enqueue overview refresh, process queue for orderbooks, `update_optionchain()` writes **`latest_optionchain`**.
2. **Underlying pipeline**: Search `insCode`, fetch closing price info, Redis keys **`underlying_overview`** and **`underlying_symbol_to_inscode`**.
3. **Scanner HTTP path**: `StrategyScannerService` (see `services/strategy_scanner_service.py`) resolves option chain data, invokes **`StrategyRegistry`** from `strategy_framework`, returns **`Opportunity`** models.
4. **Legacy Long Box alerting**: `services/arbitrage_scanner_service.py` + `strategies/long_box.py` / CSV / Telegram dedupe remains a separate operational pattern from the generalized scanner.

## Strategy implementation pattern

- **`strategy_framework/interface.py`**: Strategy contract.
- **`strategy_framework/registry.py` / `default_registry.py`**: Register one class per logical strategy variant (e.g. long vs short box).
- **`strategy_framework/strategies/*.py`**: Concrete strategies; shared math in **`pricing.py`**, **`ytm.py`**, **`moneyness.py`**, **`breakeven_commission.py`**.
- **`strategy_framework/scanner.py`**: Filtering, sorting, top-N orchestration aligned with docs.

## API surface (scanner)

- `POST /scanner/scan` — body matches `models/api/scanner` / `StrategyScanRequest`; supports `FilterRule`, `SortRule`, optional `top_n`.
- `GET /scanner/get_available_strategies` — keys from the live registry.

## Redis keys (see `docs/ARCHITECTURE.md`)

Notable: `app_config`, `overview`, `latest_optionchain`, `underlying_overview`, `underlying_symbol_to_inscode`, `metrics:staleness`, `sent_opp:*`.
