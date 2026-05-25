# Egress IP rotation (optional)

Outbound TSETMC requests can rotate across multiple IPv4 source addresses on the host. When disabled, behavior is unchanged from a single default route.

## Configuration

| Source | Key / variable | Notes |
|--------|----------------|-------|
| Redis / file `app_config` | `egress_ips` | JSON array of IPv4 strings (max 16). Primary when non-empty after normalization. |
| Environment | `EGRESS_IPS` | Comma/space-separated IPv4 list. Used when `app_config.egress_ips` is empty or missing. |
| Disabled | `[]` / unset | No source binding; one shared `aiohttp` session. |

Example:

```json
"egress_ips": ["203.0.113.10", "203.0.113.11"]
```

## Application behavior

- [`clients/tsetmc_client.py`](../clients/tsetmc_client.py): round-robin `TCPConnector(local_addr=(ip, 0))` per configured IP.
- Bind/connect failure: one retry on the default session (no `local_addr`); metric label `fallback`.
- [`core/rate_limiter.py`](../core/rate_limiter.py): shared Redis bucket capacity scales as **`rate_limit_max_items × len(egress_ips)`** (multiply-global model).
- [`GET /utils/get_rate_limit`](../main.py): returns `egress_ips`, `egress_ips_count`, `egress_multiplier`, `max_items_configured`, `max_items_effective`.
- HTTP metrics: `egress_ip`, `bind_fallback`, and `by_egress_ip` on [`GET /metrics/get_tsetmc_http`](../main.py).

`max_concurrent_http` is **not** auto-scaled; raise it manually if needed when adding IPs.

## Host prerequisites

Each address must be configured on the host and routable:

```bash
ip -4 addr show
ip route get 8.8.8.8 from <each-egress-ip>
```

From the process namespace that runs the app (container or host):

```bash
python -c "import socket; s=socket.socket(); s.bind(('<ip>', 0)); print('ok')"
```

## Deployment profiles

### Compose (current production)

**While `egress_ips` is empty:** keep default bridge networking in [`compose-prod.yaml`](../compose-prod.yaml).

**When enabling `egress_ips` on a multi-IP VPS:**

1. Add IP aliases on the host (`ip addr add …`).
2. Set `egress_ips` in Redis `app_config` (or `EGRESS_IPS` on services).
3. Set **`network_mode: host`** on `aggregator_node` and all Celery worker services.
4. Leave **nginx** on bridge; point [`deploy/nginx/nginx.prod.conf`](../deploy/nginx/nginx.prod.conf) at `http://host.docker.internal:8000` and add to the nginx service:

   ```yaml
   extra_hosts:
     - "host.docker.internal:host-gateway"
   ```

Rollback: clear `egress_ips`, revert compose network mode, restore `proxy_pass http://aggregator_node:8000`.

### Dokku (future)

Do not put the full stack on host network — Dokku’s nginx/SSL/`PORT` model conflicts with that.

Recommended split:

| Dokku app | Network | `egress_ips` |
|-----------|---------|--------------|
| Web (uvicorn) | Default bridge | `[]` unless API must call TSETMC with rotation |
| Worker (Celery) | Host network via docker-options | Full list |

```bash
dokku docker-options:add <worker-app> deploy "--network=host"
```

Set `EGRESS_IPS` or `app_config` on the worker app only.

**Alternative:** ipvlan/macvlan so containers get routable IPs from your pool; or scale workers to N with one IP per dyno and `egress_ips: ["that-ip"]`.

Avoid bridge + host SNAT-only rotation while using in-app `local_addr` binding.

## Verification

1. `GET /utils/get_rate_limit` — check `egress_multiplier` and `max_items_effective`.
2. `GET /metrics/get_tsetmc_http` — confirm `by_egress_ip` spreads across configured addresses.
3. Watch logs for `egress bind/request failed` / `fallback` (usually wrong network mode or missing host aliases).
