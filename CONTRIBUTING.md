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
# Fork repo
# Clone hasil fork
git clone https://github.com/<username>/stb-mcp-server
cd stb-mcp-server

# Setup development
python3 -m venv venv
source venv/bin/activate
pip install -e .

# Buat branch
git checkout -b feat/fitur-keren

# Coding...
# Pastikan tool berfungsi:
echo '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' | \
  timeout 5 venv/bin/python3 -m stb_mcp_server 2>/dev/null

# Commit & Push
git add .
git commit -m "feat: deskripsi fitur"
git push origin feat/fitur-keren

# Buka Pull Request ke https://github.com/lightnet19/stb-mcp-server
```

## Panduan

### Tool Baru
Tambahkan fungsi di `stb_mcp_server/server.py` dengan decorator `@mcp.tool()`:

```python
@mcp.tool()
async def stb_nama_tool(param: str) -> str:
    """Deskripsi tool (wajib — ini yang muncul di Hermes)."""
    return _ssh("perintah di STB")
```

### SSH Pattern
Gunakan fungsi `_ssh()` untuk eksekusi remote — sudah handle:
- Timeout
- Error handling
- SSH key & proxy

### Coding Style
- Python 3.10+
- Type hints
- Docstring wajib untuk setiap tool

## Lisensi
Dengan berkontribusi, Anda setuju kontribusi Anda berada di bawah lisensi MIT.
