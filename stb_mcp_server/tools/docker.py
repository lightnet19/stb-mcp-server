from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

from ..core import Ctx, ToolFactory
from ..policy import container_name, q, redact

FMT_PS = "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"
FMT_STATS = "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"
FMT_RESTART = "{{.Names}} {{.Status}}"


def register(mcp: FastMCP, ctx: Ctx, tool: ToolFactory) -> None:
    @tool("stb_docker_list", "readonly", readOnlyHint=True, openWorldHint=False)
    async def stb_docker_list(all: bool = False) -> str:
        """Daftar container Docker di STB: nama, image, status, port.

        Args:
            all: True untuk menyertakan container yang berhenti.
        """
        flag = "-a " if all else ""
        return await ctx.run(f"docker ps {flag}--format {q(FMT_PS)}", timeout=15)

    @tool("stb_docker_logs", "readonly", readOnlyHint=True, openWorldHint=False)
    async def stb_docker_logs(container: str, lines: Annotated[int, Field(ge=1, le=500)] = 50) -> str:
        """Log terakhir sebuah container (rahasia umum diredaksi).

        Args:
            container: Nama container.
            lines: Jumlah baris terakhir (1–500, default 50).
        """
        c = container_name(container)
        return redact(await ctx.run(f"docker logs --tail {int(lines)} {q(c)} 2>&1", timeout=20))

    @tool("stb_docker_restart", "operator", destructiveHint=False, idempotentHint=True, openWorldHint=False)
    async def stb_docker_restart(container: str) -> str:
        """Restart sebuah container Docker lalu tampilkan statusnya.

        Args:
            container: Nama container yang direstart.
        """
        c = container_name(container)
        return await ctx.run(
            f"docker restart {q(c)} >/dev/null && "
            f"docker ps -a --filter {q('name=^/' + c + '$')} --format {q(FMT_RESTART)}",
            timeout=60,
        )

    @tool("stb_docker_stats", "readonly", readOnlyHint=True, openWorldHint=False)
    async def stb_docker_stats(container: str = "") -> str:
        """Pemakaian CPU/RAM container. Kosongkan 'container' untuk semua container.

        Args:
            container: Nama container (opsional).
        """
        target = f" {q(container_name(container))}" if container else ""
        return await ctx.run(f"docker stats --no-stream --format {q(FMT_STATS)}{target}", timeout=20)
