# Host metrics from Proxmox VE

## Verified environment and data flow

This procedure describes the supplied, verified environment: **Proxmox VE 9.1.1**, unprivileged LXC **120**, and a read-only bind mount from the PVE host. The host timer writes a JSON snapshot every 30 seconds; the monitor reads the snapshot from inside the container. The monitor does not run `sensors` or read host network counters inside the LXC when `pve.host_metrics_file` is configured.

```text
PVE host sensors + nic0 counters
       │ systemd timer (30 s)
       ▼
/var/lib/homelab-monitor-host/metrics.json
       │ read-only bind mount, LXC 120
       ▼
/mnt/pve-host/metrics.json ──► HomeLab Monitor
```

The host script writes an atomic JSON file containing an ISO 8601 UTC timestamp, the coretemp package/Core 0–3 readings, and `nic0` byte counters. Network rates are calculated inside the monitor from consecutive fresh snapshots and their timestamps. A file older than 90 seconds is treated as stale.

## Install on the PVE host

Run the following commands in a root shell on the Proxmox host. `lm-sensors` is only needed if `sensors -j` is not already available; it provides the requested CPU readings. Network counters are read directly from sysfs and do not depend on that package.

```bash
pveversion
pveversion | grep -F 'pve-manager/9.1.1'
command -v sensors || (apt-get update && apt-get install -y lm-sensors)
sensors -j

install -d -o root -g root -m 0755 /var/lib/homelab-monitor-host
cat >/usr/local/sbin/homelab-monitor-host-metrics.py <<'PY'
#!/usr/bin/python3
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess

OUTPUT = Path("/var/lib/homelab-monitor-host/metrics.json")
INTERFACE = "nic0"
CPU_LABELS = {
    "Package id 0": "package",
    "Core 0": "core_0",
    "Core 1": "core_1",
    "Core 2": "core_2",
    "Core 3": "core_3",
}


def finite_number(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def cpu_temperatures():
    result = {key: None for key in CPU_LABELS.values()}
    try:
        completed = subprocess.run(
            ["sensors", "-j"], capture_output=True, check=True, text=True, timeout=5
        )
        chips = json.loads(completed.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return result

    if not isinstance(chips, dict):
        return result
    for chip_name, chip in chips.items():
        if not isinstance(chip_name, str) or not chip_name.casefold().startswith("coretemp"):
            continue
        if not isinstance(chip, dict):
            continue
        for label, key in CPU_LABELS.items():
            if result[key] is not None:
                continue
            section = chip.get(label)
            if not isinstance(section, dict):
                continue
            for name, value in section.items():
                if isinstance(name, str) and name.endswith("_input"):
                    result[key] = finite_number(value)
                    if result[key] is not None:
                        break
    return result


def read_counter(name):
    path = Path("/sys/class/net") / INTERFACE / "statistics" / name
    try:
        value = int(path.read_text(encoding="ascii").strip())
    except (OSError, UnicodeError, ValueError):
        return None
    return value if value >= 0 else None


def main():
    temperatures = cpu_temperatures()
    network = {
        "interface": INTERFACE,
        "rx_bytes": read_counter("rx_bytes"),
        "tx_bytes": read_counter("tx_bytes"),
    }
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "cpu_temperatures_celsius": temperatures,
        "network": network,
    }
    temporary = OUTPUT.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, separators=(",", ":")) + "\n", encoding="utf-8")
    os.chmod(temporary, 0o644)
    os.replace(temporary, OUTPUT)


if __name__ == "__main__":
    main()
PY
chmod 0755 /usr/local/sbin/homelab-monitor-host-metrics.py

cat >/etc/systemd/system/homelab-monitor-host-metrics.service <<'UNIT'
[Unit]
Description=Write host CPU temperature and nic0 metrics for HomeLab Monitor
After=local-fs.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/homelab-monitor-host-metrics.py
User=root
Group=root
NoNewPrivileges=true
PrivateTmp=true
ProtectHome=true
ProtectSystem=strict
ReadWritePaths=/var/lib/homelab-monitor-host
UNIT

cat >/etc/systemd/system/homelab-monitor-host-metrics.timer <<'UNIT'
[Unit]
Description=Refresh HomeLab Monitor host metrics every 30 seconds

[Timer]
OnBootSec=10s
OnUnitActiveSec=30s
AccuracySec=1s
Unit=homelab-monitor-host-metrics.service

[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
systemctl enable --now homelab-monitor-host-metrics.timer
systemctl start homelab-monitor-host-metrics.service
```

The script deliberately records unavailable sensors/counters as JSON `null` and still writes the snapshot. Confirm the timer, service and file on the host:

```bash
systemctl status homelab-monitor-host-metrics.timer --no-pager
systemctl list-timers homelab-monitor-host-metrics.timer
systemctl status homelab-monitor-host-metrics.service --no-pager
cat /var/lib/homelab-monitor-host/metrics.json | python3 -m json.tool
stat -c '%A %U:%G %n' /var/lib/homelab-monitor-host /var/lib/homelab-monitor-host/metrics.json
```

The directory is `root:root` mode `0755`, and the atomically replaced file is mode `0644`; that lets an unprivileged container read the file without granting it write access to host metrics.

## Add the read-only mount to LXC 120

On the PVE host, add the mount point:

```bash
pct set 120 -mp0 /var/lib/homelab-monitor-host,mp=/mnt/pve-host,ro=1
grep '^mp0:' /etc/pve/lxc/120.conf
```

Restart the LXC to apply a new mount point:

```bash
pct reboot 120
pct status 120
```

Test that the service account can read the JSON and that writes are rejected. The `touch` test must print `read-only bind mount confirmed` and exit successfully:

```bash
pct exec 120 -- su -s /bin/sh homelab-monitor -c \
  'test -r /mnt/pve-host/metrics.json && cat /mnt/pve-host/metrics.json'
pct exec 120 -- sh -ec '
  if touch /mnt/pve-host/.write-test 2>/dev/null; then
    rm -f /mnt/pve-host/.write-test
    echo "ERROR: bind mount accepted a write"
    exit 1
  else
    echo "read-only bind mount confirmed"
  fi
'
```

The expected config entry is exactly:

```text
mp0: /var/lib/homelab-monitor-host,mp=/mnt/pve-host,ro=1
```

## Configure HomeLab Monitor in the LXC

Add this key under the existing `pve:` section in `/etc/homelab-monitor/config.yaml`. Keep the existing API URL/token settings intact:

```yaml
pve:
  host_metrics_file: /mnt/pve-host/metrics.json
```

Then restart the monitor and check its API. No SMART API settings or permissions change:

```bash
systemctl restart homelab-monitor
systemctl status homelab-monitor --no-pager
curl -fsS http://127.0.0.1:8080/api/v1/pve | python3 -m json.tool
```

Under the matching node, `cpu_temperatures_celsius` contains `package_id_0` and `core_0` through `core_3`. The `network` object contains raw counters and both rates. The first sample has `null` rates; a process restart also starts with a fresh baseline. Stale data, invalid JSON, a missing/unreadable file, a changed host boot ID where available, or counters that decrease never produce negative rates. SMART temperatures and the three SMART counters continue to come from the Proxmox API.

## Diagnostics

On the host, verify the input values and update timer:

```bash
sensors -j | python3 -m json.tool
cat /sys/class/net/nic0/statistics/rx_bytes
cat /sys/class/net/nic0/statistics/tx_bytes
systemctl list-timers homelab-monitor-host-metrics.timer
journalctl -u homelab-monitor-host-metrics.service -n 50 --no-pager
```

Inside the LXC, verify mount visibility, read-only status, timestamp freshness and API fields:

```bash
pct exec 120 -- findmnt -no SOURCE,TARGET,OPTIONS /mnt/pve-host
pct exec 120 -- cat /mnt/pve-host/metrics.json
pct exec 120 -- systemctl status homelab-monitor --no-pager
pct exec 120 -- curl -fsS http://127.0.0.1:8080/api/v1/pve | python3 -m json.tool
journalctl -u homelab-monitor -n 100 --no-pager
```

**Verification note:** the deployment details and mount syntax above are documented for the supplied Proxmox VE 9.1.1/LXC 120 environment. They were not executed against the user's host as part of this source-code change.
