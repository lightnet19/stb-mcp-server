from typing import List, Literal

from fastmcp import FastMCP
from pydantic import Field

from ..core import Ctx, ToolFactory

SYSINFO = r"""
set +e
echo '=== OS ==='; grep -E 'PRETTY_NAME|VERSION_ID|VERSION_CODENAME' /etc/os-release 2>/dev/null
echo '=== KERNEL ==='; uname -r
echo '=== CPU ==='; echo "Core: $(nproc)"; grep -m1 'model name' /proc/cpuinfo | cut -d: -f2
echo '=== RAM ==='; free -h | awk '/^Mem/ {print "Total: "$2"  Used: "$3"  Available: "$7}'
echo '=== DISK ==='; df -h -x tmpfs -x devtmpfs -x overlay -x squashfs 2>/dev/null
echo '=== UPTIME ==='; uptime
echo '=== LOAD ==='; cat /proc/loadavg
echo '=== TEMP ==='
for z in /sys/class/thermal/thermal_zone*; do
  [ -r "$z/temp" ] && echo "$(cat "$z/type" 2>/dev/null): $(( $(cat "$z/temp") / 1000 ))°C"
done
true
"""

CASAOS = r"""
set +e
echo '=== CasaOS services ==='
for s in casaos casaos-gateway casaos-message-bus casaos-user-service casaos-local-storage casaos-app-management; do
  printf '%s: ' "$s"; systemctl is-active "$s" 2>&1
done
printf 'version: '; (casaos -v 2>/dev/null || echo unknown)
echo '=== System ==='; free -h | grep Mem; df -h / | tail -1; uptime
true
"""

# langkah -> (perintah nyata, perintah dry-run)
CLEAN_STEPS = {
    "apt_cache": ("apt-get clean 2>&1", "du -sh /var/cache/apt/archives 2>&1"),
    "journal": (
        "journalctl --rotate 2>&1; journalctl --vacuum-size=20M 2>&1 | tail -1",
        "journalctl --disk-usage 2>&1",
    ),
    "docker_dangling": ("docker image prune -f 2>&1 | tail -1", "docker images -f dangling=true 2>&1"),
    "docker_build_cache": ("docker builder prune -f 2>&1 | tail -1", "docker system df 2>&1"),
    "docker_unused_images": ("docker image prune -a -f 2>&1 | tail -1", "docker system df 2>&1"),
}
Step = Literal["apt_cache", "journal", "docker_dangling", "docker_build_cache", "docker_unused_images"]


def _DEFAULT_STEPS() -> List[Step]:  # noqa: N802
    return ["apt_cache", "journal", "docker_dangling"]


def register(mcp: FastMCP, ctx: Ctx, tool: ToolFactory) -> None:
    @tool("stb_system_info", "readonly", readOnlyHint=True, openWorldHint=False)
    async def stb_system_info() -> str:
        """Informasi sistem server STB: OS, kernel, CPU, RAM, disk, uptime, load, suhu semua zona."""
        return await ctx.run(SYSINFO, timeout=15)

    @tool("stb_casaos_status", "readonly", readOnlyHint=True, openWorldHint=False)
    async def stb_casaos_status() -> str:
        """Status layanan CasaOS (systemd), versi, serta ringkasan RAM/disk/uptime."""
        return await ctx.run(CASAOS, timeout=15)

    @tool("stb_cleanup_root", "operator", destructiveHint=True, idempotentHint=True, openWorldHint=False)
    async def stb_cleanup_root(
        dry_run: bool = True,
        steps: List[Step] = Field(default_factory=lambda: _DEFAULT_STEPS()),
    ) -> str:
        """Bersihkan root filesystem STB secara selektif. Default DRY-RUN (hanya melaporkan).

        Args:
            dry_run: True = hanya tampilkan apa yang akan dibersihkan. Set False untuk benar-benar menghapus.
            steps: Langkah yang dijalankan. 'docker_unused_images' menghapus SEMUA image yang tidak
                dipakai container berjalan (image app yang sedang dihentikan ikut hilang) — pakai hati-hati.
        """
        parts = ["set +e", "echo '== sebelum =='; df -h / | tail -1"]
        for s in dict.fromkeys(steps):
            real, dry = CLEAN_STEPS[s]
            parts.append(f"echo '== {s} =='; {dry if dry_run else real}")
        parts += ["echo '== sesudah =='; df -h / | tail -1", "true"]
        out = await ctx.run("\n".join(parts), timeout=120)
        return ("[DRY-RUN] tidak ada yang dihapus\n" if dry_run else "") + out
