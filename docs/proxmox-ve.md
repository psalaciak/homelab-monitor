# Proxmox VE

Version 0.4 collects core node metrics through the Proxmox VE HTTPS API. It needs a dedicated, read-only API token.

## Configuration

Set the following in `/etc/homelab-monitor/config.yaml`:

```yaml
pve:
  enabled: true
  base_url: https://pve.example.lan:8006
  api_token_id: monitoring@pam!homelab-monitor
  api_token_secret: replace-with-the-secret-value
  verify_tls: true
```

Keep `verify_tls: true` when Proxmox has a trusted certificate. It can be set to `false` for a self-signed certificate on an isolated homelab network, but that removes certificate verification and should be a temporary measure.

Give the token the minimum read-only permissions required to list nodes and read their status. The API token secret is sensitive: keep the configuration readable only by the `homelab-monitor` service group, as the installer does by default.

Restart the service after changing the configuration:

```bash
sudo systemctl restart homelab-monitor
```

## API

`GET /api/v1/pve` returns a dictionary of nodes with status, CPU utilization, core count, used and total memory, uptime, and one/five/fifteen-minute load averages. The same payload is embedded in `GET /api/v1/status` for Home Assistant.

