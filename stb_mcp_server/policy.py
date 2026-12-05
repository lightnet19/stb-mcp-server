"""Validasi input, denylist path sensitif, dan redaksi rahasia."""

import fnmatch
import posixpath
import re
import shlex
from typing import Iterable

from fastmcp.exceptions import ToolError

q = shlex.quote

CONTAINER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
UNIT_RE = re.compile(r"^[A-Za-z0-9@:._-]{1,128}$")


def container_name(name: str) -> str:
    if not CONTAINER_RE.match(name or ""):
        raise ToolError("nama container tidak valid (hanya huruf, angka, '_', '.', '-')")
    return name


def abs_path(path: str) -> str:
    """Kembalikan path absolut ternormalisasi (belum di-quote)."""
    if not path or "\x00" in path or not path.startswith("/"):
        raise ToolError("path harus absolut dan tidak boleh kosong")
    return posixpath.normpath(path)


# ── Path sensitif: ditolak oleh stb_read_file kecuali allow_sensitive (admin) ──
SENSITIVE_PATTERNS = (
    "/etc/shadow*",
    "/etc/gshadow*",
    "/etc/sudoers*",
    "/etc/ssl/private/*",
    "*/.ssh/*",
    "/root/.ssh*",
    "*/id_rsa*",
    "*/id_ed25519*",
    "*/id_ecdsa*",
    "*.pem",
    "*.key",
    "/proc/*/environ",
    "/etc/casaos/*.conf",
)


def is_sensitive(path: str) -> bool:
    p = posixpath.normpath(path)
    return any(fnmatch.fnmatchcase(p, pat) for pat in SENSITIVE_PATTERNS)


# ── Redaksi rahasia ──
_PEM = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S)
_BCRYPT = re.compile(r"\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}")
_KV = re.compile(
    r"(?im)^(?P<k>[ \t\-]*[\w.\-]*(?:password|passwd|secret|token|api[_-]?key|private_key)[\w.\-]*"
    r"\s*[:=]\s*)(?!\*\*\*)\S.*$"
)


# Inline: "password=abc", "token: abc" di tengah baris, dan "--password abc" pada argumen CLI
_INLINE = re.compile(
    r"(?i)(\b[\w.\-]*(?:password|passwd|secret|token|api[_-]?key)[\w.\-]*\s*[=:]\s*)(?!\*\*\*)[^\s&;\"']+"
)
_FLAG = re.compile(r"(?i)(--?(?:password|passwd|pass|token|secret|api[_-]?key)[ =])(?!\*\*\*)[^\s&;\"']+")


def redact(text: str) -> str:
    text = _PEM.sub("[PRIVATE KEY REDACTED]", text)
    text = _BCRYPT.sub("***", text)
    text = _KV.sub(lambda m: m.group("k") + "***", text)
    text = _INLINE.sub(lambda m: m.group(1) + "***", text)
    return _FLAG.sub(lambda m: m.group(1) + "***", text)


# ── Pengaman perintah berbahaya: BUKAN batas keamanan (mudah dielakkan) ──
_DANGEROUS = [
    (re.compile(r"\brm\s+(-[a-zA-Z]*\s+)*-[a-zA-Z]*[rR][a-zA-Z]*\s+(-[a-zA-Z]+\s+)*/(\s|\*|$)"), "rm -rf /"),
    (re.compile(r"\bmkfs(\.\w+)?\b"), "mkfs"),
    (re.compile(r"\bdd\b[^|;&]*\bof=/dev/"), "dd ke /dev/"),
    (re.compile(r">\s*/dev/(sd|mmcblk|nvme)"), "tulis langsung ke blok device"),
    (re.compile(r":\(\)\s*\{"), "fork bomb"),
    (re.compile(r"\b(shutdown|poweroff|halt|reboot)\b"), "shutdown/reboot"),
]


def check_exec(command: str) -> None:
    for rx, label in _DANGEROUS:
        if rx.search(command):
            raise ToolError(f"perintah ditolak oleh pengaman ({label}). Jalankan manual di STB bila memang disengaja.")


def check_allowlist(command: str, patterns: Iterable[str]) -> None:
    """Bila allowlist diset, perintah harus cocok PENUH dengan salah satu regex.

    Perintah majemuk (``;``, ``&&``, ``|``, ``$(``, backtick, newline) ditolak saat allowlist aktif,
    agar pola seperti ``uptime`` tidak bisa ditumpangi perintah lain.
    """
    pats = list(patterns)
    if not pats:
        return
    if re.search(r"[;&|`\n<>]|\$\(|\$\{", command):
        raise ToolError("perintah majemuk/redirect tidak diizinkan saat STB_EXEC_ALLOW aktif")
    if not any(re.fullmatch(p, command.strip()) for p in pats):
        raise ToolError("perintah tidak ada di allowlist (STB_EXEC_ALLOW)")
