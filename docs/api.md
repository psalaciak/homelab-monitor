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

Interactive OpenAPI documentation is available at `/docs` when the service is running.

