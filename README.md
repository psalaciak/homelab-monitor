# HomeLab Monitor

HomeLab Monitor is a lightweight monitoring API for a homelab. It exposes one versioned HTTP API, keeps collection work out of request handlers, and is designed to grow from local ZFS monitoring to PVE, Home Assistant, network devices and UPS status.

## v1.0.0

- FastAPI application with dependency-managed `Application`, configuration, cache and logger in the `homelab_monitor` package.
- `GET /health` for liveness checks.
- `GET /api/v1/status` as the future single source for Home Assistant.
- Background ZFS collector based on `zpool list -H -p`; it automatically discovers pools and respects `zfs.ignore_pools`.
- `GET /api/v1/pools` and `GET /api/v1/pool/{name}` for individual ZFS pool data.
- A ready-to-copy Home Assistant package that performs a single request to `/api/v1/status` per refresh cycle. See [the Home Assistant guide](docs/home-assistant.md).
- Optional Proxmox VE API collector for node CPU, memory, load, uptime and status. See [the Proxmox VE guide](docs/proxmox-ve.md).
- Optional TrueNAS SCALE 25.10 WebSocket JSON-RPC collector for ZFS pools, disk inventory, scrub schedules/history and active alerts. See [the TrueNAS guide](docs/truenas.md).
- Home Assistant custom integration that dynamically creates and updates entities for every TrueNAS pool found in the API snapshot.
- ZFS scrub state, last completion timestamp and error count, plus `/ready` for dependency-aware readiness checks.

## Documentation

- [API reference](docs/api.md)
- [Home Assistant](docs/home-assistant.md)
- [Proxmox VE](docs/proxmox-ve.md)
- [TrueNAS SCALE](docs/truenas.md)
- [Operations and security](docs/operations.md)
- [Changelog](CHANGELOG.md)
- YAML configuration and a hardened systemd service definition.
- Test coverage for configuration validation and both API endpoints.

## Local development

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
cp config.example.yaml config.yaml
uv sync --all-groups
uv run pytest
uv run homelab-monitor
```

The server listens on `http://0.0.0.0:8080` by default. OpenAPI documentation is at `/docs`.

## Configuration

Set `HOMELAB_MONITOR_CONFIG` to choose a configuration file; otherwise the application reads `./config.yaml`. Start from `config.example.yaml`.

## Debian installation

From a checked-out release, review `config.example.yaml`, then run:

```bash
sudo ./install.sh
```

The installer requires `uv`, creates a dedicated `homelab-monitor` system user, preserves an existing configuration at `/etc/homelab-monitor/config.yaml`, and enables the service. Verify it with:

```bash
curl http://localhost:8080/health
systemctl status homelab-monitor
```

To remove only the service, run `sudo ./uninstall.sh`. Configuration, installed application files and collected data are deliberately retained.
