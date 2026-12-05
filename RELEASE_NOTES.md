## ⚠️ Pembaruan keamanan — pengguna 0.1.x disarankan segera upgrade

Rilis ini memperbaiki kerentanan injeksi perintah pada beberapa tool, mengaktifkan verifikasi host key SSH,
dan menghapus host serta identitas pribadi yang sebelumnya ter-hardcode di paket. Versi 0.1.x tidak lagi didukung.

## Perubahan yang memutus kompatibilitas

| Perubahan | Yang perlu dilakukan |
|---|---|
| `STB_MODE` default **`readonly`**. Tool `stb_write_file`, `stb_execute`, `stb_docker_restart`, dan `stb_cleanup_root` tidak muncul kecuali mode dinaikkan | Tambahkan `STB_MODE=admin` (atau `operator`) di file env instance Anda |
| `STB_HOST` **wajib**; tidak ada lagi host bawaan. Default `STB_KEY` kini `~/.ssh/id_ed25519` | Isi `STB_HOST`, dan set `STB_KEY` eksplisit bila memakai kunci lain |
| `stb_execute` mewajibkan argumen `reason` (dicatat di audit log) | Agen harus menyertakan alasan |
| `stb_cleanup_root` default `dry_run=true`; tidak lagi menjalankan `docker system prune -a` maupun menghapus `/var/lib/apt/lists` | Set `dry_run=false` dan pilih `steps` secara sadar |
| Kegagalan tool kini `isError: true` (sebelumnya string `ERROR…` berstatus sukses) | Klien yang mem-parse string error perlu menyesuaikan |
| `requires-python` naik ke **≥ 3.11** (`fastmcp` 4.2+ tidak dapat dipasang di 3.10) | Pakai Python 3.11 atau lebih baru |

## Keamanan

- Argumen divalidasi dan di-quote; isi file dikirim lewat stdin, bukan baris perintah. `stb_write_file` kini atomik, membuat backup, dan mengikuti symlink.
- Verifikasi host key SSH aktif (`accept-new` atau `yes`), `BatchMode`, dan timeout juga diberlakukan di sisi STB.
- Mode akses `readonly` / `operator` / `admin`: tool di luar mode tidak didaftarkan sama sekali, dan setiap tool membawa anotasi MCP (`readOnlyHint`, `destructiveHint`).
- Redaksi rahasia (password, token, hash bcrypt, private key) dan denylist path sensitif pada `stb_read_file`.
- Allowlist opsional untuk `stb_execute` lewat `STB_EXEC_ALLOW`, ditambah audit log JSONL (izin 0600).
- `.gitignore` kini mencakup `*.env` dan `.stb*.env`.
- Panduan penerapan di sisi STB: [`docs/hardening.md`](docs/hardening.md).

## Perbaikan

- Server benar-benar async: panggilan paralel dan `ping` tidak lagi saling blokir.
- `stb_docker_stats`, `stb_docker_restart`, `stb_adguard_stats`, `stb_casaos_status`, dan `stb_system_info` diperbaiki.
- `stb_adguard_stats` memakai kredensial lewat stdin dan menampilkan ringkasan (env baru: `STB_ADGUARD_USER`, `STB_ADGUARD_PASSWORD`, `STB_ADGUARD_URL`).
- SSH ControlMaster aktif secara default (`STB_MULTIPLEX=0` untuk mematikan).
- Keluaran dibatasi dan timeout divalidasi.

## Packaging dan rekayasa

- Perintah `stb-mcp-server` kini tersedia, jadi `uvx stb-mcp-server` dapat dijalankan.
- Versi tunggal di `__init__.py`; `serverInfo.version` kini melaporkan versi paket, bukan versi FastMCP.
- Dependensi tak terpakai (`paramiko`, `httpx`) dihapus; `fastmcp>=4.2,<5`.
- `server.json` disesuaikan dengan variabel env yang dipakai dan lolos skema resmi MCP Registry.
- README utama berbahasa Inggris, versi Indonesia di `README.id.md`.
- 123 tes (unit, properti, protokol stdio, integrasi `sshd` nyata), cakupan 95%, `ruff` dan `mypy --strict`, CI di Python 3.11–3.13.

## Upgrade

```bash
pip install --upgrade "stb-mcp-server>=0.3.0"
```

Tambahkan ke file env instance Anda bila sebelumnya memakai tool tulis atau eksekusi:

```bash
STB_MODE=admin
STB_KEY=/path/ke/kunci/ssh
```

Rincian lengkap ada di [`CHANGELOG.md`](CHANGELOG.md).

**Full Changelog**: https://github.com/lightnet19/stb-mcp-server/compare/ebfb0cf...v0.3.0
