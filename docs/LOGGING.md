# Logging

Structured application logging (militarybot-style JSONL). Independent of OpenTelemetry (`SOLON_OTEL_ENABLED`).

Domain arbitrage JSONL under `logs/arb_opportunities/` is separate — see [ARCHITECTURE.md](ARCHITECTURE.md).

## Configuration

| Variable | Purpose |
|----------|---------|
| `DEBUG` | Dev vs prod logging config |
| `LOGGER_NAME` | Logger prefix (default `tsetmc_logger`) |
| `CELERY_LOG_BASENAME` | **Prod only:** per-worker file `logs/{basename}.log.jsonl` (e.g. `celery_arb` in [compose-prod.yaml](../compose-prod.yaml)) |

## Output

- **stderr:** human-readable (INFO+)
- **file:** `logs/app.log.jsonl` (dev) or `logs/{CELERY_LOG_BASENAME}.log.jsonl` (prod workers)
- Timestamps: **Asia/Tehran**

## Usage

```python
from core.custom_logger import get_logger

logger = get_logger()
```

## Docker

Production compose mounts `./logs:/app/logs` on all services.
