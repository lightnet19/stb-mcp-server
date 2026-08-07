"""
MCP Server untuk manajemen server STB (Amlogic S9xx / Armbian).
Memberikan akses SSH, Docker, dan CasaOS control via tool Hermes Agent.
"""
import json
import os
import subprocess
import re

from fastmcp import FastMCP, settings as fastmcp_settings

__version__ = "0.1.0"
fastmcp_settings.show_server_banner = False
mcp = FastMCP("stb-server")

# ─── Konfigurasi SSH ───────────────────────────────────────────────
# Host dapat di-override via env (STB_HOST/STB_USER/STB_KEY/STB_PROXY_HOST)
# sehingga satu server bisa melayani banyak STB (instance MCP terpisah).
SSH_HOST = os.getenv("STB_HOST", "sshstb.your-domain.example.com")
SSH_USER = os.getenv("STB_USER", "root")
SSH_KEY = os.path.expanduser(os.getenv("STB_KEY", "~/.ssh/stb_alfajri"))
SSH_PROXY_HOST = os.getenv("STB_PROXY_HOST", SSH_HOST)
SSH_PROXY = (
    "/usr/local/bin/cloudflared access ssh --hostname %s" % SSH_PROXY_HOST
    if SSH_PROXY_HOST
    else None
)


def _ssh(command: str, timeout: int = 30) -> str:
    """Jalankan command via SSH, return stdout."""
    ssh_cmd = [
        "ssh",
        "-i", SSH_KEY,
        "-o", "StrictHostKeyChecking=no",
        "-o", "UserKnownHostsFile=/dev/null",
        "-o", "ConnectTimeout=15",
    ]
    if SSH_PROXY:
        ssh_cmd.append("-o")
        ssh_cmd.append(f"ProxyCommand={SSH_PROXY}")
    ssh_cmd.append(f"{SSH_USER}@{SSH_HOST}")
    ssh_cmd.append(command)
    try:
        r = subprocess.run(
            ssh_cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if r.returncode != 0:
            return f"ERROR({r.returncode}): {r.stderr.strip() or r.stdout.strip()}"
        return r.stdout.strip()
    except subprocess.TimeoutExpired:
        return "ERROR: Command timed out after %ss" % timeout
    except Exception as e:
        return f"ERROR: {e}"


def _parse_df(output: str) -> list:
    """Parse output df -h jadi list dict."""
    lines = [l.strip() for l in output.split("\n") if l.strip()]
    result = []
    for line in lines[1:]:  # skip header
        parts = line.split()
        if len(parts) >= 6:
            result.append({
                "filesystem": parts[0],
                "size": parts[1],
                "used": parts[2],
                "avail": parts[3],
                "use_pct": parts[4],
                "mounted": parts[5],
            })
    return result


# ─── TOOLS ─────────────────────────────────────────────────────────

@mcp.tool()
async def stb_execute(command: str, timeout: int = 30) -> str:
    """Jalankan perintah shell apapun di server STB via SSH.

    Args:
        command: Perintah shell yang akan dijalankan (contoh: 'ls -la /', 'uptime')
        timeout: Timeout dalam detik (default: 30, max: 120)
    """
    if timeout > 120:
        timeout = 120
    return _ssh(command, timeout=timeout)


@mcp.tool()
async def stb_read_file(path: str) -> str:
    """Baca isi file dari server STB.

    Args:
        path: Path lengkap file di STB (contoh: '/DATA/AppData/adguard-home/opt/adguardhome/conf/AdGuardHome.yaml')
    """
    return _ssh(f"cat {path}", timeout=15)


@mcp.tool()
async def stb_write_file(path: str, content: str) -> str:
    """Tulis konten ke file di server STB. HATI-HATI: ini overwrite file!

    Args:
        path: Path lengkap file tujuan
        content: Isi file yang akan ditulis
    """
    # Escape content untuk shell
    escaped = content.replace("'", "'\\''")
    return _ssh(
        f"cat > {path} << 'HERMESEOF'\n{content}\nHERMESEOF",
        timeout=15,
    )


@mcp.tool()
async def stb_system_info() -> str:
    """Informasi lengkap sistem server STB: OS, kernel, CPU, RAM, disk, uptime, load."""
    output = _ssh(
        "echo '=== OS ==='; cat /etc/os-release 2>/dev/null | grep -E 'PRETTY_NAME|VERSION_ID|VERSION_CODENAME'; "
        "echo '=== KERNEL ==='; uname -r; "
        "echo '=== CPU ==='; echo -n 'Core: '; nproc; cat /proc/cpuinfo | grep 'model name' | head -1 | cut -d: -f2; "
        "echo '=== RAM ==='; free -h | grep Mem | awk '{print \"Total: \"$2\"  Used: \"$3\"  Available: \"$7}'; "
        "echo '=== DISK ==='; df -h / /DATA 2>/dev/null | tail -2; "
        "echo '=== UPTIME ==='; uptime; "
        "echo '=== LOAD ==='; cat /proc/loadavg; "
        "echo '=== TEMP ==='; cat /sys/class/thermal/thermal_zone*/temp 2>/dev/null | head -1 | awk '{print $1/1000\"°C\"}'",
        timeout=15,
    )
    return output


@mcp.tool()
async def stb_docker_list() -> str:
    """Daftar semua container Docker yang berjalan di STB.
    Returns: tabel Nama, Image, Status, Ports.
    """
    return _ssh(
        "docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'",
        timeout=10,
    )


@mcp.tool()
async def stb_docker_logs(container: str, lines: int = 50) -> str:
    """Lihat log terakhir dari container Docker tertentu.

    Args:
        container: Nama container (adguard-home, n8n, cloudflared)
        lines: Jumlah baris log terakhir (default: 50)
    """
    if lines > 500:
        lines = 500
    return _ssh(
        f"docker logs {container} --tail {lines} 2>&1",
        timeout=15,
    )


@mcp.tool()
async def stb_docker_restart(container: str) -> str:
    """Restart container Docker tertentu.

    Args:
        container: Nama container yang akan direstart (adguard-home, n8n, cloudflared)
    """
    return _ssh(f"docker restart {container} && docker ps --filter name={container} --format '{{.Names}} {{.Status}}'", timeout=20)


@mcp.tool()
async def stb_docker_stats(container: str = "") -> str:
    """Lihat resource usage (CPU/RAM) container Docker. Kosongkan untuk semua container.

    Args:
        container: Nama container (opsional). Jika kosong, tampilkan semua.
    """
    if container:
        return _ssh(f"docker stats {container} --no-stream --format '{{.Name}} | CPU: {{.CPUPerc}} | RAM: {{.MemUsage}}'", timeout=10)
    return _ssh("docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}'", timeout=15)


@mcp.tool()
async def stb_adguard_config() -> str:
    """Baca konfigurasi terkini AdGuard Home (upstream DNS, rate limit, cache, dll)."""
    return _ssh(
        "grep -E 'upstream_mode:|upstream_timeout:|ratelimit:|cache_size:|cache_optimistic:|cache_ttl_min:|cache_ttl_max:|fastest_timeout:|upstream_dns:' /DATA/AppData/adguard-home/opt/adguardhome/conf/AdGuardHome.yaml | head -20",
        timeout=10,
    )


@mcp.tool()
async def stb_adguard_full_config() -> str:
    """Baca FULL konfigurasi AdGuard Home (seluruh file YAML)."""
    return _ssh(
        "cat /DATA/AppData/adguard-home/opt/adguardhome/conf/AdGuardHome.yaml",
        timeout=10,
    )


@mcp.tool()
async def stb_adguard_stats() -> str:
    """Statistik DNS dari AdGuard Home via API internal (perlu auth)."""
    return _ssh(
        "curl -s -u alfajri:$(grep -oP 'password: \\$2a[^ ]+' /DATA/AppData/adguard-home/opt/adguardhome/conf/AdGuardHome.yaml) http://localhost:80/control/stats 2>&1 | head -c 2000",
        timeout=10,
    )


@mcp.tool()
async def stb_cleanup_root() -> str:
    """Bersihkan root filesystem STB: apt cache, docker prune, journal log."""
    steps = []
    r1 = _ssh("apt clean -y 2>&1 | tail -1", timeout=30)
    steps.append(f"apt clean: {r1}")
    r2 = _ssh("apt autoclean -y 2>&1 | tail -1", timeout=30)
    steps.append(f"apt autoclean: {r2}")
    r3 = _ssh("docker system prune -a -f 2>&1 | tail -1", timeout=30)
    steps.append(f"docker prune: {r3}")
    r4 = _ssh("journalctl --rotate 2>&1; journalctl --vacuum-size=20M 2>&1 | tail -1", timeout=20)
    steps.append(f"journal: {r4}")
    r5 = _ssh("rm -rf /var/lib/apt/lists/* 2>&1", timeout=10)
    steps.append(f"apt lists: {r5}")
    r6 = _ssh("df -h / | tail -1 | awk '{print $5, \"used —\", $4, \"free\"}'", timeout=10)
    steps.append(f"result: {r6}")
    return "\n".join(steps)


@mcp.tool()
async def stb_casaos_status() -> str:
    """Cek status CasaOS: versi, system info yang dilaporkan, health."""
    return _ssh(
        "echo '=== CasaOS Version ==='; grep -o 'v[0-9.]\\+' /DATA/AppData/adguard-home/opt/adguardhome/conf/AdGuardHome.yaml 2>/dev/null; "
        "echo '=== System ==='; free -h | grep Mem; df -h / | tail -1; uptime",
        timeout=10,
    )


def main():
    """Jalankan MCP server dengan transport stdio untuk kompatibilitas Hermes."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
