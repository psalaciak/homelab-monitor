# HomeLab Monitor contributor notes

- Runtime: Python 3.11+, FastAPI, Uvicorn and `uv`.
- The production package is `homelab_monitor`; do not put request-time system commands in API routes.
- Collectors refresh the in-memory cache in the background. Routes must only read from it.
- Keep public endpoints versioned under `/api/v1`; `/health` remains the unversioned liveness endpoint.
- Configure deployments through YAML and preserve backwards-compatible configuration keys where possible.
- Run `uv run pytest` before submitting a change.
- The systemd unit must run as the unprivileged `homelab-monitor` account.
