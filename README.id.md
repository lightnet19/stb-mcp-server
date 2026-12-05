# STB MCP Server

> mcp-name: io.github.lightnet19/stb-mcp-server

[![MCP Registry](https://img.shields.io/static/v1?label=MCP%20Registry&message=io.github.lightnet19%2Fstb-mcp-server&color=blue)](https://registry.modelcontextprotocol.io/v0/servers?search=stb-mcp-server)
[![PyPI version](https://img.shields.io/pypi/v/stb-mcp-server.svg)](https://pypi.org/project/stb-mcp-server/)

[English](README.md) · **Bahasa Indonesia**

MCP Server untuk mengelola server STB (Amlogic S9xx / Armbian) lewat SSH — opsional via Cloudflare Tunnel —
dengan tool untuk sistem, Docker, AdGuard Home, dan CasaOS. Dibuat untuk [Hermes Agent](https://hermes-agent.nousresearch.com)
dan klien MCP apa pun yang mendukung transport stdio. Oleh [Fuad Al Fajri](https://github.com/lightnet19).

> ⚠️ **Server ini memberi LLM akses ke mesin Anda.** Baca [Model keamanan](#model-keamanan). Default-nya
> **read-only**; kemampuan menulis dan menjalankan perintah harus diaktifkan sadar lewat `STB_MODE`.

## Tools

| Tool | Mode min. | Fungsi |
|------|:--------:|--------|
| `stb_system_info` | readonly | OS, kernel, CPU, RAM, disk, uptime, load, suhu semua zona |
| `stb_casaos_status` | readonly | Status layanan systemd CasaOS + versi |
| `stb_docker_list` | readonly | Daftar container (`all=true` untuk yang berhenti) |
| `stb_docker_logs` | readonly | Log container (1–500 baris, rahasia diredaksi) |
| `stb_docker_stats` | readonly | CPU/RAM container |
| `stb_read_file` | readonly | Baca file (path sensitif ditolak, rahasia diredaksi) |
| `stb_adguard_config` | readonly | Parameter utama AdGuard Home |
| `stb_adguard_full_config` | readonly | Seluruh YAML AdGuard (password/token/private key diredaksi) |
| `stb_adguard_stats` | readonly | Ringkasan statistik DNS via API (perlu `STB_ADGUARD_*`) |
| `stb_docker_restart` | operator | Restart container |
| `stb_cleanup_root` | operator | Pembersihan selektif; **default dry-run** |
| `stb_write_file` | admin | Tulis file atomik + backup otomatis |
| `stb_execute` | admin | Jalankan perintah shell (wajib `reason`, dicatat di audit log) |

Tool di luar mode aktif **tidak didaftarkan** — LLM tidak melihatnya sama sekali. Setiap tool membawa anotasi MCP
(`readOnlyHint`/`destructiveHint`) sehingga klien dapat menerapkan kebijakan persetujuan otomatis.

## Instalasi

Prasyarat: Python ≥ 3.11, OpenSSH client, kunci SSH ke STB, dan `cloudflared` di PATH bila memakai Cloudflare Tunnel.

```bash
pip install stb-mcp-server            # atau: uvx stb-mcp-server
```

Dari source:

```bash
git clone https://github.com/lightnet19/stb-mcp-server && cd stb-mcp-server
python3 -m venv venv && source venv/bin/activate
pip install -e ".[dev]"
```

### Konfigurasi klien MCP

```jsonc
// Claude Desktop / Claude Code / Cursor (mcpServers)
{
  "stb": {
    "command": "uvx",
    "args": ["stb-mcp-server"],
    "env": { "STB_HOST": "stb.example.com", "STB_KEY": "/home/me/.ssh/stb_agent", "STB_MODE": "readonly" }
  }
}
```

Hermes Agent: `hermes mcp add stb --command "$(pwd)/run.sh"` (membaca `.stb1.env`).

## Konfigurasi (environment)

| Variabel | Default | Keterangan |
|----------|---------|------------|
| `STB_HOST` | — **wajib** | Hostname/IP STB |
| `STB_KEY` | `~/.ssh/id_ed25519` | Private key SSH (disarankan kunci khusus agen) |
| `STB_USER` | `root` | User SSH |
| `STB_PORT` | `22` | Port SSH |
| `STB_MODE` | `readonly` | `readonly` \| `operator` \| `admin` |
| `STB_PROXY_HOST` | = `STB_HOST` | Host untuk `cloudflared access ssh`. **Kosongkan** (`STB_PROXY_HOST=`) untuk koneksi langsung LAN/VPN |
| `STB_HOSTKEY_POLICY` | `accept-new` | `accept-new` (TOFU) atau `yes` (host key wajib sudah ada di known_hosts) |
| `STB_KNOWN_HOSTS` | `~/.config/stb-mcp/known_hosts` | File known_hosts khusus server ini |
| `STB_MULTIPLEX` | `true` | SSH ControlMaster: koneksi dipakai ulang (jauh lebih cepat lewat Cloudflare). `0` untuk mematikan |
| `STB_EXEC_ALLOW` | — | File allowlist regex (satu per baris) untuk `stb_execute`; lihat [docs/hardening.md](docs/hardening.md) |
| `STB_MAX_OUTPUT` | `60000` | Batas byte keluaran per panggilan |
| `STB_MAX_TIMEOUT` | `120` | Batas timeout (detik) |
| `STB_MAX_WRITE` | `1000000` | Batas byte `stb_write_file` |
| `STB_AUDIT_LOG` | `~/.local/state/stb-mcp/audit.jsonl` | `off` untuk menonaktifkan |
| `STB_ADGUARD_URL` | `http://127.0.0.1:3000` | URL panel AdGuard **dari sisi STB** |
| `STB_ADGUARD_USER` / `STB_ADGUARD_PASSWORD` | — | Kredensial panel (password plaintext) untuk `stb_adguard_stats` |
| `STB_ADGUARD_CONF` | path CasaOS standar | Lokasi `AdGuardHome.yaml` |

> `STB_HOST` kini wajib dan tidak ada default pribadi. Server berhenti dengan pesan jelas (exit 2) bila konfigurasi salah.

### Multi-host

Daftarkan satu instance MCP per STB, masing-masing dengan file env sendiri (`.stb1.env`, `.stb2.env`, … — sudah di-gitignore):

```bash
# .stb2.env — STB2 lewat LAN/OVPN, tanpa proxy
STB_HOST=10.0.0.5
STB_KEY=/home/me/.ssh/stb2_agent
STB_PROXY_HOST=
STB_MODE=operator
```

```bash
STB_ENV_FILE=/path/.stb2.env hermes mcp add stb2 --command "/path/stb-mcp-server/run.sh"
```

## Model keamanan

Data dari STB (log, isi file, nama domain DNS) masuk ke konteks LLM; teks di dalamnya dapat berisi *prompt injection*.
Karena itu:

1. **Least privilege.** Mulai dari `readonly`. Naikkan ke `operator`/`admin` hanya bila perlu, dan idealnya di instance terpisah.
2. **Kunci khusus agen** di `authorized_keys` STB dengan pembatasan, mis.
   `restrict,from="IP.agen" ssh-ed25519 AAAA… mcp-agent`, dan pertimbangkan user non-root dengan `sudoers` terbatas.
3. **Lindungi endpoint SSH.** Pasang Cloudflare Access (service token) pada hostname SSH — jangan hanya tunnel publik.
4. **Host key diverifikasi** (`accept-new` atau `yes`); `StrictHostKeyChecking=no` tidak pernah dipakai. Catatan: dengan multiplexing
   (`STB_MULTIPLEX`), koneksi yang sudah terbuka dipakai ulang tanpa memeriksa host key lagi sampai koneksi itu kedaluwarsa.
5. **Tanpa interpolasi shell.** Argumen divalidasi/di-quote; konten file dikirim lewat stdin; nama container divalidasi ketat.
6. **Redaksi & denylist.** Password, token, hash bcrypt, dan private key diredaksi dari keluaran tool; `stb_read_file` menolak
   path sensitif (termasuk lewat symlink). Ini *best-effort*, bukan jaminan.
7. **Pengaman `stb_execute`** menolak pola jelas-merusak (`rm -rf /`, `mkfs`, `dd of=/dev/…`, `reboot`). Ini jaring pengaman,
   **bukan batas keamanan**: mudah dielakkan. Batas sesungguhnya adalah mode, kunci SSH, dan hak user di STB.
8. **Audit log** JSONL (izin 0600) mencatat setiap panggilan; argumen diredaksi dan isi `content` hanya dicatat sebagai hash.

Panduan penerapan di sisi STB (kunci terbatas, user non-root, Cloudflare Access, `sshd`): [docs/hardening.md](docs/hardening.md).
Melaporkan kerentanan: lihat [SECURITY.md](SECURITY.md).

## Cara kerja

```
[Klien MCP] ─stdio→ [stb-mcp-server] ─ssh (opsional: cloudflared)→ [STB]
```

Memakai OpenSSH CLI (`ssh_config`, ssh-agent, dan kunci FIDO tetap berfungsi), dijalankan async sehingga panggilan paralel tidak saling blokir.
Timeout diberlakukan juga di sisi STB (`timeout -k`), sehingga proses tidak tertinggal. Bila klien MCP membatalkan panggilan,
proses `ssh` lokal dihentikan, tetapi perintah di STB berjalan sampai batas `timeout`-nya habis.

## Troubleshooting

| Gejala | Penyebab / solusi |
|---|---|
| `koneksi SSH gagal: Permission denied` | `STB_KEY` salah, atau kunci belum ada di `authorized_keys` STB. `BatchMode` aktif, jadi kunci ber-passphrase harus dimuat ke ssh-agent |
| `Host key verification failed` | Kunci host STB berubah (reinstall?) atau mode `STB_HOSTKEY_POLICY=yes` tanpa entri di `STB_KNOWN_HOSTS`. Periksa sidik jari, lalu hapus entri lama di file known_hosts server ini |
| `cloudflared` tidak ditemukan / koneksi menggantung | Pasang `cloudflared` di PATH. Untuk koneksi langsung (LAN/VPN) set `STB_PROXY_HOST=` (kosong) |
| Tool `stb_execute`/`stb_write_file` tidak muncul | Mode default `readonly`. Set `STB_MODE=admin` di file env instance |
| `STB_HOST wajib diisi` saat start | Variabel env tidak sampai ke proses; periksa `.stb1.env` dan wrapper `run.sh` |
| `stb_adguard_stats`: kredensial belum diset | Isi `STB_ADGUARD_USER`/`STB_ADGUARD_PASSWORD` (password plaintext panel) dan `STB_ADGUARD_URL` bila port bukan 3000 |
| Perubahan konfigurasi aplikasi tidak terlihat container | `stb_write_file` mengganti inode; file yang di-bind-mount satu per satu butuh restart container |

## Struktur

```
stb_mcp_server/
├── config.py   # Settings dari env + validasi
├── ssh.py      # SSHRunner async (BatchMode, host key, timeout, batas keluaran)
├── policy.py   # validator, denylist path, redaksi, pengaman exec
├── audit.py    # audit log JSONL
├── core.py     # Ctx + dekorator tool (mode, anotasi, audit, error → isError)
├── server.py   # create_server() + main()
└── tools/      # system, docker, files, adguard, shell
docs/           # hardening.md
tests/          # unit, kontrak, properti (hypothesis), protokol stdio, integrasi sshd nyata
```

## Pengembangan

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check . && mypy && pytest -q   # pytest memberlakukan cakupan ≥ 85%
```

Lihat [CONTRIBUTING.md](CONTRIBUTING.md) dan [CHANGELOG.md](CHANGELOG.md). Lisensi: MIT.
