# Observability (iran_tsetmc_reader)

## Environment

`.env` / `.env.dev` — per deployment set `service.instance.id`:

```bash
SOLON_OTEL_ENABLED=0
# OTEL_RESOURCE_ATTRIBUTES=deployment.environment=production,service.namespace=solon,service.instance.id=reader-03
```

## Code

- [`main.py`](../main.py) — `configure_fastapi("iran_tsetmc_reader", instrument_aiohttp_client=True)`
- TSETMC aiohttp calls instrumented via `opentelemetry-instrumentation-aiohttp-client`

## Ten reader nodes

See [READER_NODES_DEPLOY.md](../../solon_observability/docs/READER_NODES_DEPLOY.md) — only `OTEL_RESOURCE_ATTRIBUTES` / `READER_INSTANCE_ID` differs per Dokku app.
