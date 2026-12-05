"""Konteks bersama dan dekorator tool (mode akses, anotasi, audit, pemetaan error)."""
import functools
import time
from typing import Callable, Optional

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations

from .audit import Audit
from .config import Settings
from .ssh import SSHError


class Ctx:
    def __init__(self, settings: Settings, runner, audit: Audit):
        self.settings = settings
        self.runner = runner
        self.audit = audit

    async def run(self, command: str, *, timeout: int = 30, stdin: Optional[bytes] = None,
                  ok_codes=(0,)) -> str:
        """Jalankan perintah; kegagalan menjadi ToolError (isError=true)."""
        timeout = max(1, min(int(timeout), self.settings.max_timeout))
        try:
            r = await self.runner.run(command, timeout=timeout, stdin=stdin)
        except SSHError as e:
            raise ToolError(str(e)) from e
        if r.rc == 255:
            raise ToolError(f"koneksi SSH gagal: {r.stderr.strip() or 'tanpa pesan'}")
        if r.rc in (124, 137):
            raise ToolError(f"perintah melebihi batas waktu {timeout}s di STB")
        body = r.stdout
        if r.truncated:
            body += f"\n…[dipotong; batas {self.settings.max_output} byte]"
        if r.rc not in ok_codes:
            raise ToolError(f"exit {r.rc}\n--- stdout ---\n{body}\n--- stderr ---\n{r.stderr.strip()}")
        return body.rstrip("\n")


def make_tool(mcp: FastMCP, ctx: Ctx) -> Callable:
    """Pabrik dekorator: ``@tool(nama, level_min, **hint_anotasi)``."""

    def tool(name: str, level: str, **hints):
        def deco(fn):
            if not ctx.settings.allows(level):
                return fn  # di luar mode: tool tidak didaftarkan sama sekali

            @functools.wraps(fn)
            async def wrapper(*args, **kwargs):
                t0 = time.monotonic()
                try:
                    out = await fn(*args, **kwargs)
                except ToolError as e:
                    ctx.audit.record(name, kwargs, False, int((time.monotonic() - t0) * 1000), error=str(e))
                    raise
                except Exception as e:  # noqa: BLE001 - jangan bocorkan trace ke klien
                    ctx.audit.record(name, kwargs, False, int((time.monotonic() - t0) * 1000),
                                     error=f"{type(e).__name__}: {e}")
                    raise ToolError(f"kesalahan internal: {type(e).__name__}") from e
                ctx.audit.record(name, kwargs, True, int((time.monotonic() - t0) * 1000),
                                 size=len(out) if isinstance(out, str) else 0)
                return out

            mcp.tool(name=name, annotations=ToolAnnotations(**hints))(wrapper)
            return fn

        return deco

    return tool
