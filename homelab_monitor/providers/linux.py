"""Controlled execution of local monitoring commands."""

from __future__ import annotations

import asyncio
import os


class CommandError(RuntimeError):
    """A local command could not be started or completed successfully."""


class LinuxCommandProvider:
    def __init__(self, timeout_seconds: float = 15) -> None:
        self._timeout_seconds = timeout_seconds

    async def run(self, *command: str) -> str:
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**os.environ, "LC_ALL": "C", "LANG": "C"},
            )
        except OSError as exc:
            raise CommandError(f"Cannot start {' '.join(command)}: {exc}") from exc

        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=self._timeout_seconds)
        except TimeoutError as exc:
            process.kill()
            await process.communicate()
            raise CommandError(
                f"{' '.join(command)} timed out after {self._timeout_seconds:g} seconds."
            ) from exc
        if process.returncode != 0:
            message = stderr.decode("utf-8", errors="replace").strip()
            raise CommandError(f"{' '.join(command)} exited with {process.returncode}: {message}")
        return stdout.decode("utf-8", errors="strict")
