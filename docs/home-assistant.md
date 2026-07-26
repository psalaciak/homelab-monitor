# Home Assistant

HomeLab Monitor is designed to make one request per refresh cycle. Home Assistant requests `GET /api/v1/status`; the REST sensor stores the complete `zfs` object in its attributes, and template sensors derive individual entities locally.

## Install the package

1. Copy [`home_assistant/homelab-monitor.yaml`](../home_assistant/homelab-monitor.yaml) to Home Assistant as `config/packages/homelab-monitor.yaml`.
2. Replace `192.168.1.10` with the address of the HomeLab Monitor API.
3. Replace every `Tank` occurrence if your ZFS pool has another name. Add the four template sensors again for each additional pool, changing its name and `unique_id`.
4. Ensure packages are enabled in Home Assistant's `configuration.yaml`:

   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```

5. Validate the configuration and restart Home Assistant.

## Result

The package creates these entities for `Tank`:

- `sensor.homelab_monitor` — collector state and raw API attributes.
- `sensor.homelab_monitor_tank_health`
- `sensor.homelab_monitor_tank_used`
- `sensor.homelab_monitor_tank_free`
- `sensor.homelab_monitor_tank_capacity`
- `sensor.homelab_monitor_tank_scrub`
- `sensor.homelab_monitor_tank_scrub_errors`

The same package contains optional CPU and used-memory sensors for the PVE node named `pve1`. Change the name in the templates to your actual Proxmox node name.

The data-size sensors are returned in bytes, so Home Assistant can convert them to a suitable display unit. If the API or ZFS collector is unavailable, the main sensor becomes `unknown` or `error`; the numeric pool sensors become unavailable instead of reporting a misleading zero.
