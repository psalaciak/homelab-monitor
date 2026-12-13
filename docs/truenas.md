# TrueNAS SCALE

HomeLab Monitor supports TrueNAS SCALE 25.10's versioned JSON-RPC 2.0 API over WebSocket. The collector opens one WebSocket per refresh, authenticates once, calls `pool.query`, `disk.query`, `pool.scrub.query` and `alert.list`, then closes the connection. Collection runs alongside the local ZFS and PVE collectors; an unavailable TrueNAS does not prevent their refresh.

## API key and permissions

Create a user-linked API key for the monitoring service account in TrueNAS under **My API Keys**. Assign the read-only roles needed by the queried methods: `POOL_READ`, `DISK_READ`, `POOL_SCRUB_READ` and `ALERT_LIST_READ`. A read-only administrator account can also be used. Do not put the key in this repository or pass it as a command-line argument.

Add the key to the local `/etc/homelab-monitor/config.yaml` only. Restrict that file to the service account as done by the installer.

```yaml
truenas:
  enabled: true
  base_url: wss://192.168.50.71/api/current
  api_key: "SET_THIS_ONLY_IN_THE_LOCAL_CONFIG"
  verify_tls: true
  timeout_seconds: 15
```

The placeholder above is not a real key. Leave `verify_tls: true` when TrueNAS uses a trusted certificate. For a local self-signed certificate, set it to `false`; this disables certificate verification for this WebSocket only. The integration remains disabled by default, so old configuration files continue to work unchanged.

The existing `zfs.ignore_pools` list also filters TrueNAS pools. For example, the default `boot-pool` exclusion does not hide data pools such as `Tank` or `Backup`.

## API response

`GET /api/v1/truenas` returns the latest cached object:

```json
{
  "status": "ok",
  "pools": [
    {
      "name": "Tank",
      "status": "ONLINE",
      "health": "healthy",
      "healthy": true,
      "size": 4000000000000,
      "used": 1000000000000,
      "free": 3000000000000,
      "used_percent": 25.0,
      "errors": {"read": 0, "write": 0, "checksum": 0},
      "warning": false
    }
  ],
  "disks": [],
  "scrubs": [
    {
      "pool": "Tank",
      "enabled": true,
      "schedule": {"minute": "00", "hour": "00"},
      "last_state": "FINISHED",
      "last_scrub_at": "2026-01-02T03:04:05",
      "progress_percent": null,
      "reported_percentage": 75.0,
      "errors": 0
    }
  ],
  "alerts": [],
  "last_updated": "2026-01-02T03:04:05+00:00",
  "error": null
}
```

The response also appears under `truenas` in `GET /api/v1/status`; `collectors.truenas.status` reports `ok`, `disabled` or `error`. On a failed refresh, the endpoint remains available, reports the error and retains the most recent successful data and timestamp when available. `/ready` reports degraded while an enabled collector is failing.

Pool discovery is automatic. Every pool returned by `pool.query` is processed through the same schema; no pool names are built into the collector. Only `zfs.ignore_pools` filters pools. Topology, per-pool error totals, disk assignment and scrub information remain associated with the matching pool. The Home Assistant custom integration creates entities for each returned pool and discovers later additions without configuration edits.

Pool sizes are byte counts. Pool and disk errors are reported as read/write/checksum counters when TrueNAS provides them. SMART information is included when present in the returned disk record; TrueNAS 25.10's `disk.query` does not itself expose SMART telemetry fields. Disk assignment is inferred from the disk record or TrueNAS's own vdev topology. Disks reported with a QEMU model have their serial number suppressed because it is a virtual identifier. TrueNAS disk temperature is not used: virtual QEMU disks do not expose physical drive temperatures. Those continue to come from the Proxmox SMART collector, without any guessed mapping between the TrueNAS virtual disks and Proxmox devices.

For `FINISHED` scrubs, an API percentage other than 100 is retained as `reported_percentage` and `progress_percent` is `null`. Missing scrub history also remains `null`.

## Home Assistant

The package at `home_assistant/homelab-monitor.yaml` stores the aggregate response as attributes and retains optional PVE node sensors. Install `home_assistant/custom_components/homelab_monitor` into Home Assistant's `custom_components` directory, then add the integration in **Settings > Devices & services** and choose the existing REST sensor. It creates a Home Assistant device and dynamic sensors for every TrueNAS pool, including pools added later. See the [Home Assistant guide](home-assistant.md) for the full setup steps.
