import hashlib
import re
from typing import Optional

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from ..core import Ctx, ToolFactory
from ..policy import abs_path, is_sensitive, q, redact

_MODE_RE = re.compile(r"^[0-7]{3,4}$")

WRITE_SCRIPT = r"""
set -e
p=$(readlink -f -- {p})
d=$(dirname -- "$p")
tmp=$(mktemp "$d/.stbmcp.XXXXXX")
trap 'rm -f "$tmp"' EXIT
cat > "$tmp"
if [ -e "$p" ]; then
  chmod --reference="$p" "$tmp" 2>/dev/null || true
  chown --reference="$p" "$tmp" 2>/dev/null || true
  if [ "{backup}" = "1" ]; then cp -p -- "$p" "$p.bak.$(date +%s)"; fi
else
  chmod 644 "$tmp"
fi
{chmod}
mv -f -- "$tmp" "$p"
wc -c < "$p"
"""


def register(mcp: FastMCP, ctx: Ctx, tool: ToolFactory) -> None:
    @tool("stb_read_file", "readonly", readOnlyHint=True, openWorldHint=False)
    async def stb_read_file(path: str, allow_sensitive: bool = False) -> str:
        """Baca isi file dari STB (maks. STB_MAX_OUTPUT byte). Path sensitif (shadow, kunci SSH, *.pem,
        *.key) ditolak; rahasia umum diredaksi.

        Args:
            path: Path absolut file di STB.
            allow_sensitive: Hanya berlaku di mode admin — izinkan path sensitif tanpa redaksi.
        """
        p = abs_path(path)
        unsafe_ok = allow_sensitive and ctx.settings.allows("admin")
        if not unsafe_ok:
            if is_sensitive(p):
                raise ToolError("path sensitif ditolak")
            real = (await ctx.run(f"readlink -f -- {q(p)}", timeout=10)).strip()
            if real and is_sensitive(real):
                raise ToolError("path sensitif ditolak (symlink menuju file sensitif)")
        out = await ctx.run(f"head -c {ctx.settings.max_output} -- {q(p)}", timeout=15)
        return out if unsafe_ok else redact(out)

    @tool("stb_write_file", "admin", destructiveHint=True, idempotentHint=True, openWorldHint=False)
    async def stb_write_file(path: str, content: str, mode: Optional[str] = None, backup: bool = True) -> str:
        """Tulis (overwrite) file di STB secara atomik (file sementara + mv). Konten dikirim lewat
        stdin, bukan baris perintah. Direktori tujuan harus sudah ada. File yang sudah ada dibackup
        ke '<path>.bak.<epoch>' (kecuali backup=False). Catatan: file yang di-bind-mount satu per satu
        ke container tidak akan terlihat berubah (inode diganti) — restart container atau tulis ke direktori.

        Args:
            path: Path absolut file tujuan.
            content: Isi file (UTF-8).
            mode: Izin oktal opsional, mis. '640'. Default: pertahankan izin file lama, atau 644.
            backup: Buat backup file lama (default True).
        """
        p = abs_path(path)
        data = content.encode()
        if len(data) > ctx.settings.max_write:
            raise ToolError(f"konten {len(data)} byte melebihi batas STB_MAX_WRITE={ctx.settings.max_write}")
        if mode is not None and not _MODE_RE.match(mode):
            raise ToolError("mode harus oktal 3–4 digit, mis. '640'")
        script = WRITE_SCRIPT.format(
            p=q(p),
            backup="1" if backup else "0",
            chmod=f'chmod {mode} "$tmp"' if mode else ":",
        )
        n = (await ctx.run(script, stdin=data, timeout=30)).strip().splitlines()[-1]
        return f"tertulis {n} byte ke {p} (sha256 {hashlib.sha256(data).hexdigest()[:16]})"
