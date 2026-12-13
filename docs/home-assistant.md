# Home Assistant

HomeLab Monitor is designed to make one request per refresh cycle. Home Assistant requests `GET /api/v1/status`; the REST sensor stores the `zfs`, `pve` and `truenas` objects in its attributes. The custom integration reads this existing entity, so it does not make another HTTP request.

## Install the package

1. Copy [`home_assistant/homelab-monitor.yaml`](../home_assistant/homelab-monitor.yaml) to Home Assistant as `config/packages/homelab-monitor.yaml`.
2. Replace `192.168.1.10` with the address of the HomeLab Monitor API.
3. If you use PVE templates, replace `pve1` with your Proxmox node name.
4. Ensure packages are enabled in Home Assistant's `configuration.yaml`:

   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```

5. Copy the `home_assistant/custom_components/homelab_monitor` directory into Home Assistant's `config/custom_components/homelab_monitor` directory, then restart Home Assistant.
6. In **Settings > Devices & services**, choose **Add integration**, search for **HomeLab Monitor**, and select the `sensor.homelab_monitor` source entity.
7. Validate the configuration and restart Home Assistant if it has not already restarted.

## Result

The package creates the shared data entity and optional PVE templates:

- `sensor.homelab_monitor` — collector state and raw API attributes.
- `sensor.homelab_monitor_pve1_cpu`
- `sensor.homelab_monitor_pve1_memory_used`
- `sensor.homelab_monitor_pve1_highest_disk_temperature`

The custom integration creates a device and the same set of sensors for every pool in the `truenas.pools` response. This includes status, health, capacity, used/free bytes, used percentage, read/write/checksum errors, scrub state/progress/errors, and topology/scrub details as entity attributes. It discovers newly added pools during its next refresh and marks sensors unavailable if a pool disappears or the TrueNAS collector is unavailable. Pool names are not listed in Home Assistant configuration.

Existing REST sensor and PVE template unique IDs are retained. The former static Tank/Backup pool templates are replaced by integration entities, so dashboards or automations using those old pool entity IDs may need to be updated once after installing the integration. Pools filtered by `zfs.ignore_pools` do not appear.

The data-size sensors are returned in bytes, so Home Assistant can convert them to a suitable display unit. If the API or a collector is unavailable, the main sensor becomes `unknown` or `error`; pool sensors become unavailable instead of reporting a misleading zero.
