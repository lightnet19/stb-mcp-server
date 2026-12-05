"""Server MCP untuk manajemen STB (Amlogic/Armbian) via SSH."""

import sys
from typing import Optional

from fastmcp import FastMCP

from . import __version__
from .audit import Audit
from .config import ConfigError, Settings
from .core import Ctx, make_tool
from .ssh import Runner, SSHRunner
from .tools import adguard, docker, files, shell, system


def create_server(settings: Settings, runner: Optional[Runner] = None) -> FastMCP:
    """Bangun instans FastMCP. ``runner`` dapat disuntikkan (untuk tes)."""
    runner = runner or SSHRunner(settings)
    ctx = Ctx(settings, runner, Audit(settings.audit_path, settings.host))
    mcp = FastMCP("stb-mcp-server", version=__version__)
    tool = make_tool(mcp, ctx)
    for mod in (system, docker, files, adguard, shell):
        mod.register(mcp, ctx, tool)
    return mcp


def main() -> None:
    try:
        settings = Settings.from_env()
    except ConfigError as e:
        print(f"[stb-mcp] konfigurasi salah: {e}", file=sys.stderr)
        raise SystemExit(2) from e
    mcp = create_server(settings)
    print(f"[stb-mcp] v{__version__} host={settings.host} mode={settings.mode}", file=sys.stderr)
    mcp.run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main()
