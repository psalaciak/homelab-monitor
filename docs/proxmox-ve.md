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

`GET /api/v1/pve` returns a dictionary of nodes with status, CPU utilization, core count, used and total memory, uptime, one/five/fifteen-minute load averages, and a `disks` array. Existing fields remain unchanged. Additive fields include `memory_used_percent`, CPU core temperatures, network traffic counters/rates for `nic0`, and per-disk SMART CRC/reallocated/pending counters. SMART counters use raw values, and missing attributes remain `null`. The same payload is embedded in `GET /api/v1/status` for Home Assistant.

Temperatures are collected from Proxmox's SMART endpoint on the host. A disk behind a controller that does not pass SMART through, or one without a temperature sensor, will have a `null` value.

CPU temperatures and NIC traffic are read locally by the monitor process: `sensors -j` is queried when the command is already available, and `nic0` byte counters are read from `/sys/class/net/nic0/statistics`. The collector does not install `lm-sensors` or change host configuration. These values are `null` when the command/files cannot be read. In a PVE cluster, local host readings are attached only to a sole returned node or a node whose name matches the monitor process hostname; run the monitor where those host files and CPU sensor readings are visible to collect them.

The first NIC sample has `null` rates. Later rates use elapsed monotonic time. If the host boot ID changes or either counter decreases after a reset, affected rates are `null` for that sample, then rate calculation resumes from the new baseline.

The Home Assistant package provides PVE1 template sensors for memory percentage, package/core temperatures, NIC0 rates, and aggregate SMART error counters. Change `pve1` in those templates if your monitored node has a different name. The raw per-disk values remain available in the main REST sensor's `pve` attributes.

