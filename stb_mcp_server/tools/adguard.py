import json
from typing import Dict, List, Optional

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from ..core import Ctx, ToolFactory
from ..policy import q, redact

KEYS = (
    "upstream_mode:|upstream_timeout:|ratelimit:|cache_size:|cache_optimistic:|cache_ttl_min:|"
    "cache_ttl_max:|fastest_timeout:|upstream_dns:|bootstrap_dns:|protection_enabled:"
)


def _cfg_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def _top(items: Optional[List[Dict[str, int]]], n: int = 10) -> str:
    rows = []
    for it in (items or [])[:n]:
        for k, v in it.items():
            rows.append(f"  {v:>7}  {k}")
    return "\n".join(rows) or "  -"


def summarize(raw: str) -> str:
    try:
        d = json.loads(raw)
    except ValueError as e:
        raise ToolError(f"respons AdGuard bukan JSON: {raw[:200]!r}") from e
    total = d.get("num_dns_queries", 0)
    blocked = d.get("num_blocked_filtering", 0)
    pct = f"{blocked * 100 / total:.1f}%" if total else "0%"
    avg_ms = d.get("avg_processing_time", 0) * 1000
    return (
        f"Query DNS      : {total}\nDiblokir       : {blocked} ({pct})\n"
        f"Rata2 proses   : {avg_ms:.1f} ms\n"
        f"Safebrowsing   : {d.get('num_replaced_safebrowsing', 0)}  "
        f"Parental: {d.get('num_replaced_parental', 0)}  Safesearch: {d.get('num_replaced_safesearch', 0)}\n"
        f"Top domain:\n{_top(d.get('top_queried_domains'))}\n"
        f"Top diblokir:\n{_top(d.get('top_blocked_domains'))}\n"
        f"Top klien:\n{_top(d.get('top_clients'))}"
    )


def register(mcp: FastMCP, ctx: Ctx, tool: ToolFactory) -> None:
    conf = ctx.settings.adguard_conf

    @tool("stb_adguard_config", "readonly", readOnlyHint=True, openWorldHint=False)
    async def stb_adguard_config() -> str:
        """Parameter utama AdGuard Home (upstream DNS, rate limit, cache, dll)."""
        return await ctx.run(
            f"[ -r {q(conf)} ] || {{ echo 'file konfigurasi tidak ditemukan: {conf}' >&2; exit 2; }}; "
            f"grep -E {q(KEYS)} {q(conf)} | head -30; true",
            timeout=10,
        )

    @tool("stb_adguard_full_config", "readonly", readOnlyHint=True, openWorldHint=False)
    async def stb_adguard_full_config() -> str:
        """Seluruh file YAML AdGuard Home. Password/hash, token, dan private key DIREDAKSI."""
        return redact(await ctx.run(f"cat -- {q(conf)}", timeout=10))

    @tool("stb_adguard_stats", "readonly", readOnlyHint=True, openWorldHint=False)
    async def stb_adguard_stats() -> str:
        """Ringkasan statistik DNS AdGuard Home via API. Perlu env STB_ADGUARD_USER dan STB_ADGUARD_PASSWORD
        (password plaintext panel web, bukan hash), serta STB_ADGUARD_URL bila port bukan 3000."""
        s = ctx.settings
        if not (s.adguard_user and s.adguard_password):
            raise ToolError("STB_ADGUARD_USER dan STB_ADGUARD_PASSWORD belum diset di environment server MCP")
        cfg = f'user = "{_cfg_escape(s.adguard_user)}:{_cfg_escape(s.adguard_password)}"\n'
        raw = await ctx.run(
            f"curl -sS --fail --max-time 8 --config - {q(s.adguard_url + '/control/stats')}",
            stdin=cfg.encode(),
            timeout=15,
        )
        return summarize(raw)
