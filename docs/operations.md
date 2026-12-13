# Operations

## Before production use

1. Review `/etc/homelab-monitor/config.yaml`; set the listener address, refresh interval and ignored ZFS pools.
2. If PVE or TrueNAS is enabled, use a dedicated read-only credential and keep `verify_tls: true` whenever possible. See the [PVE](proxmox-ve.md) and [TrueNAS](truenas.md) guides.
3. Allow TCP port 8080 only from trusted LAN clients such as Home Assistant. HomeLab Monitor does not yet include HTTP authentication.
4. Check `curl http://localhost:8080/health` and `curl http://localhost:8080/ready` after deployment.
5. Review logs with `journalctl -u homelab-monitor -f`.

## Updating

1. Back up `/etc/homelab-monitor/config.yaml`.
2. Replace the checked-out source with the desired release.
3. Run `sudo ./install.sh` from that source directory.
4. Run the health and readiness checks above.

The installer preserves the existing configuration. It does not overwrite it automatically.

## Recovery

If a collector fails, the API retains its last valid data and marks the collector as `error` in `/api/v1/status`; `/ready` returns HTTP 503. Check the journal, source connectivity and permissions, then restart the service after resolving the cause.

