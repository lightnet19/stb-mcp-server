# STB MCP Server

MCP Server untuk kontrol penuh server STB (Amlogic S9xx / Armbian) — SSH via Cloudflare Tunnel + CasaOS.

## Tools

| Tool | Fungsi |
|------|--------|
| `stb_execute` | Jalankan perintah shell |
| `stb_read_file` | Baca file |
| `stb_write_file` | Tulis file |
| `stb_system_info` | Info sistem (CPU, RAM, disk) |
| `stb_docker_list` | Daftar container |
| `stb_docker_logs` | Log container |
| `stb_docker_restart` | Restart container |
| `stb_docker_stats` | Resource container |
| `stb_adguard_config` | Konfigurasi AdGuard |
| `stb_adguard_full_config` | Full config AdGuard |
| `stb_adguard_stats` | Statistik AdGuard |
| `stb_cleanup_root` | Bersihkan root filesystem |
| `stb_casaos_status` | Status CasaOS |

## Cara Register di Hermes

```bash
hermes mcp add stb --command "python3" --args "-m,stb_mcp_server" --cwd "/home/ubuntu/stb-mcp-server"
```

## Struktur

```
stb-mcp-server/
├── pyproject.toml
├── README.md
├── stb_mcp_server/
│   ├── __init__.py
│   ├── __main__.py
│   └── server.py
```
