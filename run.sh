#!/bin/bash
# Wrapper untuk STB MCP Server — Hermes Agent (STB1)
cd /home/ubuntu/stb-mcp-server
export PYTHONUNBUFFERED=1
# Load env lokal jika ada (gitignored — berisi kredensial instance)
if [ -f /home/ubuntu/stb-mcp-server/.stb1.env ]; then
    set -a; source /home/ubuntu/stb-mcp-server/.stb1.env; set +a
fi
exec /home/ubuntu/stb-mcp-server/venv/bin/python3 -m stb_mcp_server
