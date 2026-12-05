# Contributing to STB MCP Server

Terima kasih tertarik berkontribusi! 🎉

## Cara Berkontribusi

### 1. Report Bug
- Buka [Issues](https://github.com/lightnet19/stb-mcp-server/issues)
- Gunakan label `bug`
- Sertakan:
  - Versi OS & Python
  - Error log
  - Langkah reproduksi

### 2. Request Fitur
- Buka [Issues](https://github.com/lightnet19/stb-mcp-server/issues)
- Gunakan label `enhancement`
- Deskripsikan fitur yang diinginkan

### 3. Pull Request

```bash
git clone https://github.com/<username>/stb-mcp-server && cd stb-mcp-server
python3 -m venv venv && source venv/bin/activate
pip install -e ".[dev]"
git checkout -b feat/fitur-keren

# sebelum commit
ruff check . && pytest -q
```

Tes memakai `LocalRunner` (perintah dijalankan lewat `sh` lokal) dan, bila `sshd` tersedia, OpenSSH sungguhan —
tidak perlu STB asli. Uji manual protokol (urutan `initialize` wajib):

```bash
python3 - <<'PY' | STB_HOST=stb.example STB_KEY=~/.ssh/x python3 -m stb_mcp_server 2>/dev/null
import json
print(json.dumps({"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"t","version":"1"}}}))
print(json.dumps({"jsonrpc":"2.0","method":"notifications/initialized"}))
print(json.dumps({"jsonrpc":"2.0","id":2,"method":"tools/list"}))
PY
```

## Panduan

### Tool baru
Buat fungsi di modul `stb_mcp_server/tools/` dengan dekorator `@tool(nama, level_min, **anotasi)`:

```python
@tool("stb_contoh", "readonly", readOnlyHint=True, openWorldHint=False)
async def stb_contoh(container: str) -> str:
    """Deskripsi tool (wajib — dibaca LLM)."""
    c = container_name(container)                       # validasi input
    return await ctx.run(f"docker inspect {q(c)}")      # q = shlex.quote
```

Aturan keamanan (wajib lulus review):
- **Jangan** menyisipkan argumen mentah ke string perintah: validasi (`policy.py`) dan `shlex.quote`.
- Data/rahasia/konten file dikirim lewat `stdin=`, bukan argv.
- Pilih `level_min` serendah mungkin yang masih benar; aksi mengubah state minimal `operator`.
- Kegagalan = `ToolError` (otomatis lewat `ctx.run`), bukan string `"ERROR…"`.
- Tambahkan tes: kontrak perintah dan, untuk input bebas, kasus injeksi.

### Gaya kode
Python ≥ 3.10, type hints, docstring tool wajib, `ruff check` bersih.

## Lisensi
Dengan berkontribusi, Anda setuju kontribusi Anda berada di bawah lisensi MIT.
