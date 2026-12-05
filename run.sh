#!/bin/bash
# Wrapper STB MCP Server. Salin/ubah per instance; env kredensial dibaca dari .stb1.env (di-gitignore).
# Contoh isi .stb1.env: STB_HOST=... STB_KEY=... STB_MODE=admin   (lihat README)
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR" || exit 1
export PYTHONUNBUFFERED=1
ENV_FILE="${STB_ENV_FILE:-$DIR/.stb1.env}"
if [ -f "$ENV_FILE" ]; then
    set -a; source "$ENV_FILE"; set +a
fi
PY="$DIR/venv/bin/python3"
[ -x "$PY" ] || PY="$(command -v python3)"
exec "$PY" -m stb_mcp_server
