# Proxmox VE

The PVE collector reads node metrics and physical disk SMART temperatures through the Proxmox VE HTTPS API. It needs a dedicated, read-only API token.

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

Give the token read-only `Sys.Audit` permission to list nodes, read node status, and access `nodes/{node}/disks/list` and `nodes/{node}/disks/smart` (grant it on `/`). The API token secret is sensitive: keep the configuration readable only by the `homelab-monitor` service group, as the installer does by default.

Restart the service after changing the configuration:

```bash
sudo systemctl restart homelab-monitor
```

## API

`GET /api/v1/pve` returns a dictionary of nodes with status, CPU utilization, core count, used and total memory, uptime, one/five/fifteen-minute load averages, and a `disks` array. Each disk includes its device path, model, type, and `temperature_celsius`. A disk with unsupported or unavailable SMART temperature data is still included with a `null` temperature. The same payload is embedded in `GET /api/v1/status` for Home Assistant.

Temperatures are collected from Proxmox's SMART endpoint on the host. A disk behind a controller that does not pass SMART through, or one without a temperature sensor, will have a `null` value.

