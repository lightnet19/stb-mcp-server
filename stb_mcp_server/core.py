"""Konteks bersama dan dekorator tool (mode akses, anotasi, audit, pemetaan error)."""

import functools
import time
from typing import Any, Awaitable, Callable, Optional, Protocol, Sequence, TypeVar

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations

from .audit import Audit
from .config import Settings
from .ssh import Runner, SSHError

F = TypeVar("F", bound=Callable[..., Awaitable[Any]])


class ToolFactory(Protocol):
    """Dekorator ``@tool(nama, level_min, **hint_anotasi)``."""

    def __call__(self, name: str, level: str, **hints: bool) -> Callable[[F], F]: ...


class Ctx:
    def __init__(self, settings: Settings, runner: Runner, audit: Audit):
        self.settings = settings
        self.runner = runner
        self.audit = audit

    async def run(
        self, command: str, *, timeout: int = 30, stdin: Optional[bytes] = None, ok_codes: Sequence[int] = (0,)
    ) -> str:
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


def make_tool(mcp: FastMCP, ctx: Ctx) -> ToolFactory:
    """Pabrik dekorator: ``@tool(nama, level_min, **hint_anotasi)``."""

    def tool(name: str, level: str, **hints: bool) -> Callable[[F], F]:
        def deco(fn: F) -> F:
            if not ctx.settings.allows(level):
                return fn  # di luar mode: tool tidak didaftarkan sama sekali

            @functools.wraps(fn)
            async def wrapper(*args: Any, **kwargs: Any) -> Any:
                t0 = time.monotonic()
                try:
                    out = await fn(*args, **kwargs)
                except ToolError as e:
                    ctx.audit.record(name, kwargs, False, int((time.monotonic() - t0) * 1000), error=str(e))
                    raise
                except Exception as e:  # noqa: BLE001 - jangan bocorkan trace ke klien
                    ctx.audit.record(
                        name, kwargs, False, int((time.monotonic() - t0) * 1000), error=f"{type(e).__name__}: {e}"
                    )
                    raise ToolError(f"kesalahan internal: {type(e).__name__}") from e
                ctx.audit.record(
                    name,
                    kwargs,
                    True,
                    int((time.monotonic() - t0) * 1000),
                    size=len(out) if isinstance(out, str) else 0,
                )
                return out

            ann = ToolAnnotations(**hints)  # type: ignore[arg-type]  # hints hanya bool (readOnlyHint, dst.)
            mcp.tool(name=name, annotations=ann)(wrapper)
            return fn

        return deco

    return tool
