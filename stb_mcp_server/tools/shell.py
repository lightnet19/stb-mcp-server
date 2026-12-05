from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

from ..core import Ctx, ToolFactory
from ..policy import check_allowlist, check_exec


def register(mcp: FastMCP, ctx: Ctx, tool: ToolFactory) -> None:
    max_t = ctx.settings.max_timeout

    @tool("stb_execute", "admin", destructiveHint=True, openWorldHint=True)
    async def stb_execute(
        command: str,
        reason: Annotated[str, Field(min_length=3, max_length=300)],
        timeout: Annotated[int, Field(ge=1, le=max_t)] = 30,
    ) -> str:
        """Jalankan perintah shell sebagai user SSH di STB. Setiap panggilan dicatat di audit log.
        Bila STB_EXEC_ALLOW diset, hanya perintah yang cocok allowlist (tanpa operator majemuk) yang diterima.
        Perintah yang jelas merusak (rm -rf /, mkfs, dd ke device, reboot) ditolak oleh pengaman.

        Args:
            command: Perintah shell, mis. 'uptime'.
            reason: Alasan singkat menjalankan perintah ini (dicatat untuk audit).
            timeout: Batas waktu detik (default 30).
        """
        check_allowlist(command, ctx.settings.exec_allow)
        check_exec(command)
        return await ctx.run(command, timeout=timeout)
