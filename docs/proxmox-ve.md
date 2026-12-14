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
  # Optional. Prefer this read-only host bind mount when running in an LXC.
  # host_metrics_file: /mnt/pve-host/metrics.json
```

Keep `verify_tls: true` when Proxmox has a trusted certificate. It can be set to `false` for a self-signed certificate on an isolated homelab network, but that removes certificate verification and should be a temporary measure.

To read host CPU temperatures and `nic0` counters from a read-only bind-mounted snapshot in an LXC, see [Proxmox host metrics installation](proxmox-host-metrics.md).

Give the token read-only `Sys.Audit` permission to list nodes, read node status, and access `nodes/{node}/disks/list` and `nodes/{node}/disks/smart` (grant it on `/`). The API token secret is sensitive: keep the configuration readable only by the `homelab-monitor` service group, as the installer does by default.

Restart the service after changing the configuration:

```bash
sudo systemctl restart homelab-monitor
```

## API

`GET /api/v1/pve` returns a dictionary of nodes with status, CPU utilization, core count, used and total memory, uptime, one/five/fifteen-minute load averages, and a `disks` array. Existing fields remain unchanged. Additive fields include `memory_used_percent`, CPU core temperatures, network traffic counters/rates for `nic0`, and per-disk SMART CRC/reallocated/pending counters. SMART counters use raw values, and missing attributes remain `null`. The same payload is embedded in `GET /api/v1/status` for Home Assistant.

Temperatures are collected from Proxmox's SMART endpoint on the host. A disk behind a controller that does not pass SMART through, or one without a temperature sensor, will have a `null` value.

When `pve.host_metrics_file` is configured, CPU temperatures and NIC counters are read only from that JSON file; the monitor does not call `sensors` or inspect local `/sys/class/net/nic0`. If it is unset, the compatibility fallback queries `sensors -j` when available and reads local `nic0` counters. No packages are installed and no host settings are changed by the monitor. See [the read-only PVE host bind-mount guide](proxmox-host-metrics.md) for the file installation procedure. File-based host values attach to the sole returned PVE node; with the local-reader fallback, a multi-node response also supports a node matching the monitor process hostname.

The first NIC sample has `null` rates. Later rates use elapsed monotonic time. If the host boot ID changes or either counter decreases after a reset, affected rates are `null` for that sample, then rate calculation resumes from the new baseline.

The Home Assistant package provides PVE1 template sensors for memory percentage, package/core temperatures, NIC0 rates, and aggregate SMART error counters. Change `pve1` in those templates if your monitored node has a different name. The raw per-disk values remain available in the main REST sensor's `pve` attributes.

