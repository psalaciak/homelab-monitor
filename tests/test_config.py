from pathlib import Path

import pytest

from homelab_monitor.config import ConfigurationError, load_settings


def test_load_settings_reads_values(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("server:\n  port: 9080\nzfs:\n  ignore_pools: [boot-pool]\n", encoding="utf-8")

    settings = load_settings(path)

    assert settings.server.port == 9080
    assert settings.zfs.ignore_pools == ("boot-pool",)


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
