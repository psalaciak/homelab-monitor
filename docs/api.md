# API reference

All endpoints return JSON. The API performs no monitoring commands while handling a request; it reads the latest background collector snapshot.

| Endpoint | Purpose | Success response |
| --- | --- | --- |
| `GET /health` | Process liveness | `200` with version |
| `GET /ready` | Collector readiness | `200` when ready; `503` when a collector has failed |
| `GET /api/v1/status` | Aggregate snapshot for Home Assistant | `200` |
| `GET /api/v1/pools` | Visible ZFS pool names | `200` |
| `GET /api/v1/pool/{name}` | One ZFS pool including scrub details | `200`, or `404` when absent |
| `GET /api/v1/pve` | Optional Proxmox VE node metrics | `200` |
| `GET /api/v1/truenas` | Optional TrueNAS pools, disks, scrubs and active alerts | `200`, including a controlled `status: error` payload when unavailable |

`/health` is deliberately a liveness probe: it remains successful when an optional source is unreachable. Use `/ready` for service orchestration and alerts that need to detect a failed ZFS collector or an enabled PVE/TrueNAS collector.

## Proxmox VE metrics

`GET /api/v1/pve` returns `{"nodes": {"<node>": {...}}}`. Existing node and disk fields are retained; the additions below are backward-compatible:

- `memory_used_percent`: `memory_used / memory_total * 100`, or `null` when either value is unavailable or the total is zero.
- `disks[]`: `crc_errors`, `reallocated_sectors`, and `pending_sectors` are SMART raw counters. They use IDs 199, 5 or 196, and 197 respectively, with corresponding attribute-name fallbacks. An unavailable or ambiguous raw value is `null`.
- `cpu_temperatures_celsius`: `package_id_0`, `core_0`, `core_1`, `core_2`, and `core_3`. Only the `coretemp` chip is used; unavailable readings are `null`.
- `network`: byte counters and rates for `nic0`: `rx_bytes`, `tx_bytes`, `rx_bytes_per_second`, `tx_bytes_per_second`, `rx_mbit_per_second`, and `tx_mbit_per_second`. Rate values are `null` on the first sample and when counters reset.

Host CPU temperatures and network counters are read from `pve.host_metrics_file` when configured; otherwise the legacy best-effort local reader is used. A configured file must contain an ISO 8601 timestamp and the documented CPU/network objects. Files older than 90 seconds leave network rates `null` and reset the rate baseline. File read/JSON errors also leave host metrics unavailable without failing the PVE collector. These readings are attached to the sole returned PVE node; with the local-reader fallback, a multi-node result also supports a node matching the local hostname. Unmatched nodes are not assigned local host readings.

Interactive OpenAPI documentation is available at `/docs` when the service is running.

