# Changelog

Format mengikuti [Keep a Changelog](https://keepachangelog.com/); versi mengikuti SemVer (0.x: API dapat berubah).

## [0.3.0] — 2026-12-05
### ⚠️ Perubahan yang memutus kompatibilitas
- `STB_MODE` default **`readonly`**: `stb_write_file`, `stb_execute`, `stb_docker_restart`, `stb_cleanup_root` tidak tersedia
  kecuali `STB_MODE=operator`/`admin`. Instance yang sudah ada: tambahkan `STB_MODE=admin` ke file env.
- `STB_HOST` **wajib**; default `STB_KEY` kini `~/.ssh/id_ed25519` (set `STB_KEY` eksplisit bila memakai kunci lain).
- `stb_execute` mewajibkan argumen `reason`. `stb_cleanup_root` default `dry_run=true` dan tidak lagi menjalankan
  `docker system prune -a` maupun menghapus `/var/lib/apt/lists`.
- Kegagalan tool kini `isError: true` (sebelumnya string `ERROR…` berstatus sukses).

### Keamanan
- Memperbaiki injeksi perintah pada `stb_write_file`, `stb_read_file`, dan tool Docker. Pengguna 0.1.x **disarankan segera upgrade**.
- Verifikasi host key SSH diaktifkan (`StrictHostKeyChecking=no` dihapus); `BatchMode`, `IdentitiesOnly`, stdin terkendali.
- Menghapus host dan identitas pribadi yang ter-hardcode dari kode dan dokumentasi.
- Mode akses, anotasi MCP, redaksi rahasia, denylist path sensitif, pengaman `stb_execute`, dan audit log JSONL.
- `.gitignore` kini mencakup `*.env` dan `.stb*.env` (sebelumnya hanya `.env*`, sehingga `.stb1.env` tidak terlindungi).

### Perbaikan
- `STB_EXEC_ALLOW`: allowlist regex opsional untuk `stb_execute` (operator majemuk ditolak saat aktif).
- SSH ControlMaster aktif secara default (`STB_MULTIPLEX=0` untuk mematikan); `docs/hardening.md`.
- Server async sungguhan: panggilan paralel dan `ping` tidak lagi saling blokir.
- `stb_docker_stats`/`stb_docker_restart` (template Go rusak), `stb_adguard_stats` (kredensial via stdin + ringkasan),
  `stb_casaos_status` (kini memeriksa layanan CasaOS), `stb_system_info` (semua zona suhu).
- Timeout juga diberlakukan di STB; keluaran dibatasi; error SSH dibedakan dari exit code perintah.
- `stb_write_file`: atomik, backup, ikut symlink, mempertahankan izin, konten via stdin.

### Packaging
- Console script `stb-mcp-server` (kini `uvx stb-mcp-server` berjalan); versi tunggal di `__init__.py`; `serverInfo.version` benar.
- `server.json` lolos validasi skema resmi Registry (deskripsi dipendekkan ≤ 100 karakter).
- README utama kini berbahasa Inggris; versi Indonesia di `README.id.md`.
- `requires-python` dinaikkan ke ≥ 3.11 karena `fastmcp` 4.2+ tidak dapat dipasang di Python 3.10.
- Dependensi tak terpakai (`paramiko`, `httpx`) dihapus; `fastmcp>=4.2,<5`.
- `server.json` disesuaikan dengan variabel env yang benar-benar dipakai.
- CI (lint, tes 3.11–3.13, pip-audit, gitleaks, build), workflow rilis, Dependabot, `SECURITY.md`.

## [0.1.1] — 2026-08-07
Rilis awal di PyPI/MCP Registry. Mengandung kerentanan dan host ter-hardcode — **gunakan ≥ 0.3.0**.
