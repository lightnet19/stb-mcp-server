from typing import Annotated

from pydantic import Field

from ..policy import check_exec


def register(mcp, ctx, tool):
    max_t = ctx.settings.max_timeout

    @tool("stb_execute", "admin", destructiveHint=True, openWorldHint=True)
    async def stb_execute(
        command: str,
        reason: Annotated[str, Field(min_length=3, max_length=300)],
        timeout: Annotated[int, Field(ge=1, le=max_t)] = 30,
    ) -> str:
        """Jalankan perintah shell sebagai user SSH di STB. Setiap panggilan dicatat di audit log.
        Perintah yang jelas merusak (rm -rf /, mkfs, dd ke device, reboot) ditolak oleh pengaman.

        Args:
            command: Perintah shell, mis. 'uptime'.
            reason: Alasan singkat menjalankan perintah ini (dicatat untuk audit).
            timeout: Batas waktu detik (default 30).
        """
        check_exec(command)
        return await ctx.run(command, timeout=timeout)
