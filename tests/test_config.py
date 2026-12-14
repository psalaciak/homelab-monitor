from pathlib import Path

import pytest

from homelab_monitor.config import ConfigurationError, load_settings


def test_load_settings_reads_values(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("server:\n  port: 9080\nzfs:\n  ignore_pools: [boot-pool]\n", encoding="utf-8")

    settings = load_settings(path)

    assert settings.server.port == 9080
    assert settings.zfs.ignore_pools == ("boot-pool",)
    assert settings.truenas.enabled is False
    assert settings.pve.host_metrics_file is None


def test_load_settings_reads_optional_pve_host_metrics_path(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("pve:\n  host_metrics_file: /mnt/pve-host/metrics.json\n", encoding="utf-8")

    settings = load_settings(path)

    assert settings.pve.host_metrics_file == "/mnt/pve-host/metrics.json"


def test_load_settings_rejects_bad_port(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("server:\n  port: 70000\n", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="server.port"):
        load_settings(path)


def test_load_settings_requires_credentials_when_pve_is_enabled(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("pve:\n  enabled: true\n", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="pve.base_url"):
        load_settings(path)


def test_load_settings_requires_truenas_credentials_when_enabled(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("truenas:\n  enabled: true\n", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="truenas.base_url"):
        load_settings(path)


def test_load_settings_reads_truenas_connection_settings(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(
        "truenas:\n  enabled: true\n  base_url: wss://nas/api/current\n"
        "  api_key: local-test-secret\n  verify_tls: false\n  timeout_seconds: 7\n",
        encoding="utf-8",
    )

    settings = load_settings(path)

    assert settings.truenas.enabled is True
    assert settings.truenas.base_url == "wss://nas/api/current"
    assert settings.truenas.api_key == "local-test-secret"
    assert settings.truenas.verify_tls is False
    assert settings.truenas.timeout_seconds == 7


def test_load_settings_accepts_blank_truenas_key_when_disabled(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text('truenas:\n  enabled: false\n  api_key: ""\n', encoding="utf-8")

    settings = load_settings(path)

    assert settings.truenas.enabled is False
    assert settings.truenas.api_key is None
