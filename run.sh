#!/bin/bash
# Wrapper untuk STB MCP Server — Hermes Agent
cd /home/ubuntu/stb-mcp-server
export PYTHONUNBUFFERED=1
exec /home/ubuntu/stb-mcp-server/venv/bin/python3 -m stb_mcp_server
