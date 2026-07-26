# Changelog

All notable changes to HomeLab Monitor are documented here.

## 1.0.0 — 2026-07-27

First stable release.

- One FastAPI service with liveness (`/health`), readiness (`/ready`) and aggregate (`/api/v1/status`) endpoints.
- ZFS pool discovery, capacity, health, scrub state, scrub error count and completion timestamp.
- Optional Proxmox VE API collector for node CPU, memory, load, uptime and status.
- Home Assistant package using one aggregate HTTP request per refresh cycle.
- YAML configuration, in-memory cache, isolated collectors, systemd service and install/uninstall scripts.
- Automated tests for API contracts, configuration and ZFS/PVE parsers.

## 0.5.0

- Added ZFS scrub status and readiness checks.

## 0.4.0

- Added optional Proxmox VE monitoring.

## 0.3.0

- Added Home Assistant integration package.

## 0.2.0

- Added ZFS pool monitoring.

## 0.1.0

- Initial service foundation.

