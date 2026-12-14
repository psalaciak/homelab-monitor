"""Configuration loading and validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


class ConfigurationError(ValueError):
    """Raised when the YAML configuration is invalid."""


@dataclass(frozen=True)
class ServerSettings:
    host: str = "0.0.0.0"
    port: int = 8080


@dataclass(frozen=True)
class CacheSettings:
    refresh_seconds: int = 30


@dataclass(frozen=True)
class ZfsSettings:
    ignore_pools: tuple[str, ...] = ()


@dataclass(frozen=True)
class PveSettings:
    enabled: bool = False
    base_url: str | None = None
    api_token_id: str | None = None
    api_token_secret: str | None = None
    verify_tls: bool = True
    host_metrics_file: str | None = None


@dataclass(frozen=True)
class TruenasSettings:
    enabled: bool = False
    base_url: str | None = None
    api_key: str | None = None
    verify_tls: bool = True
    timeout_seconds: int = 15


@dataclass(frozen=True)
class LoggingSettings:
    level: str = "INFO"


@dataclass(frozen=True)
class Settings:
    server: ServerSettings = field(default_factory=ServerSettings)
    cache: CacheSettings = field(default_factory=CacheSettings)
    zfs: ZfsSettings = field(default_factory=ZfsSettings)
    pve: PveSettings = field(default_factory=PveSettings)
    truenas: TruenasSettings = field(default_factory=TruenasSettings)
    logging: LoggingSettings = field(default_factory=LoggingSettings)


def load_settings(path: Path) -> Settings:
    """Load settings from *path*, rejecting malformed or unsafe values."""
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise ConfigurationError(f"Cannot read configuration file {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ConfigurationError(f"Invalid YAML in {path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigurationError("The configuration root must be a mapping.")

    server = _mapping(raw, "server")
    cache = _mapping(raw, "cache")
    zfs = _mapping(raw, "zfs")
    pve = _mapping(raw, "pve")
    truenas = _mapping(raw, "truenas")
    logging = _mapping(raw, "logging")
    port = _integer(server.get("port", 8080), "server.port", minimum=1, maximum=65535)
    refresh = _integer(cache.get("refresh_seconds", 30), "cache.refresh_seconds", minimum=1)
    ignored = zfs.get("ignore_pools", [])
    if not isinstance(ignored, list) or not all(isinstance(pool, str) for pool in ignored):
        raise ConfigurationError("zfs.ignore_pools must be a list of strings.")
    pve_enabled = _boolean(pve.get("enabled", False), "pve.enabled")
    pve_base_url = _optional_string(pve.get("base_url"), "pve.base_url")
    pve_token_id = _optional_string(pve.get("api_token_id"), "pve.api_token_id")
    pve_token_secret = _optional_string(pve.get("api_token_secret"), "pve.api_token_secret")
    pve_host_metrics_file = _optional_string(pve.get("host_metrics_file"), "pve.host_metrics_file")
    if pve_enabled and not all((pve_base_url, pve_token_id, pve_token_secret)):
        raise ConfigurationError(
            "pve.base_url, pve.api_token_id and pve.api_token_secret are required when pve.enabled is true."
        )

    truenas_enabled = _boolean(truenas.get("enabled", False), "truenas.enabled")
    truenas_base_url = _optional_string(truenas.get("base_url"), "truenas.base_url")
    raw_truenas_api_key = truenas.get("api_key")
    truenas_api_key = (
        None
        if raw_truenas_api_key == ""
        else _optional_string(raw_truenas_api_key, "truenas.api_key")
    )
    if truenas_enabled and not all((truenas_base_url, truenas_api_key)):
        raise ConfigurationError(
            "truenas.base_url and truenas.api_key are required when truenas.enabled is true."
        )
    if truenas_base_url is not None and not truenas_base_url.startswith(("ws://", "wss://")):
        raise ConfigurationError("truenas.base_url must use ws:// or wss://.")

    return Settings(
        server=ServerSettings(host=_string(server.get("host", "0.0.0.0"), "server.host"), port=port),
        cache=CacheSettings(refresh_seconds=refresh),
        zfs=ZfsSettings(ignore_pools=tuple(ignored)),
        pve=PveSettings(
            enabled=pve_enabled,
            base_url=pve_base_url,
            api_token_id=pve_token_id,
            api_token_secret=pve_token_secret,
            verify_tls=_boolean(pve.get("verify_tls", True), "pve.verify_tls"),
            host_metrics_file=pve_host_metrics_file,
        ),
        truenas=TruenasSettings(
            enabled=truenas_enabled,
            base_url=truenas_base_url,
            api_key=truenas_api_key,
            verify_tls=_boolean(truenas.get("verify_tls", True), "truenas.verify_tls"),
            timeout_seconds=_integer(truenas.get("timeout_seconds", 15), "truenas.timeout_seconds", minimum=1, maximum=120),
        ),
        logging=LoggingSettings(level=_string(logging.get("level", "INFO"), "logging.level").upper()),
    )


def _mapping(raw: dict[str, Any], name: str) -> dict[str, Any]:
    value = raw.get(name, {})
    if not isinstance(value, dict):
        raise ConfigurationError(f"{name} must be a mapping.")
    return value


def _string(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError(f"{name} must be a non-empty string.")
    return value


def _optional_string(value: Any, name: str) -> str | None:
    if value is None:
        return None
    return _string(value, name)


def _boolean(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise ConfigurationError(f"{name} must be true or false.")
    return value


def _integer(value: Any, name: str, *, minimum: int, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum or (maximum and value > maximum):
        range_hint = f"between {minimum} and {maximum}" if maximum else f"at least {minimum}"
        raise ConfigurationError(f"{name} must be an integer {range_hint}.")
    return value
