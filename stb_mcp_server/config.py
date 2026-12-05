"""Konfigurasi server dari environment variable, dengan validasi."""

import os
import re
from dataclasses import dataclass
from typing import Mapping, Optional, Tuple

MODES = ("readonly", "operator", "admin")
_HOST_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")
_USER_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$")
_URL_RE = re.compile(r"^https?://[A-Za-z0-9.\-]+(:\d{1,5})?(/[A-Za-z0-9._/-]*)?$")
DEFAULT_ADGUARD_CONF = "/DATA/AppData/adguard-home/opt/adguardhome/conf/AdGuardHome.yaml"


class ConfigError(ValueError):
    """Konfigurasi environment tidak valid."""


def _int(env: Mapping[str, str], name: str, default: int, lo: int, hi: int) -> int:
    raw = env.get(name)
    if raw in (None, ""):
        return default
    try:
        val = int(raw)
    except ValueError as e:
        raise ConfigError(f"{name} harus bilangan bulat, dapat {raw!r}") from e
    if not lo <= val <= hi:
        raise ConfigError(f"{name} harus di antara {lo} dan {hi}")
    return val


def _bool(env: Mapping[str, str], name: str, default: bool = False) -> bool:
    raw = env.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def _load_allowlist(path: str) -> Tuple[str, ...]:
    """Baca file allowlist: satu regex per baris (baris kosong dan '#' diabaikan)."""
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            lines = [ln.strip() for ln in f if ln.strip() and not ln.lstrip().startswith("#")]
    except OSError as e:
        raise ConfigError(f"STB_EXEC_ALLOW tidak dapat dibaca: {e}") from e
    for rx in lines:
        try:
            re.compile(rx)
        except re.error as e:
            raise ConfigError(f"regex tidak valid di STB_EXEC_ALLOW ({rx!r}): {e}") from e
    if not lines:
        raise ConfigError("STB_EXEC_ALLOW kosong: semua perintah akan ditolak; hapus variabelnya atau isi regex")
    return tuple(lines)


@dataclass(frozen=True)
class Settings:
    host: str = ""
    user: str = "root"
    key: str = "~/.ssh/id_ed25519"
    proxy_host: str = ""  # kosong = koneksi langsung tanpa cloudflared
    port: int = 22
    known_hosts: str = "~/.config/stb-mcp/known_hosts"
    hostkey_policy: str = "accept-new"  # accept-new (TOFU) | yes (wajib sudah dikenal)
    mode: str = "readonly"
    max_output: int = 60000  # byte keluaran maksimum per panggilan
    max_timeout: int = 120  # detik
    max_write: int = 1_000_000  # byte maksimum stb_write_file
    audit_path: str = "~/.local/state/stb-mcp/audit.jsonl"  # "off" = nonaktif
    multiplex: bool = True  # SSH ControlMaster: koneksi dipakai ulang (STB_MULTIPLEX=0 untuk mematikan)
    exec_allow: Tuple[str, ...] = ()  # regex allowlist stb_execute (kosong = tanpa allowlist)
    adguard_url: str = "http://127.0.0.1:3000"
    adguard_user: str = ""
    adguard_password: str = ""
    adguard_conf: str = DEFAULT_ADGUARD_CONF

    def allows(self, level: str) -> bool:
        return MODES.index(self.mode) >= MODES.index(level)

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None) -> "Settings":
        env = os.environ if env is None else env
        host = env.get("STB_HOST", "").strip()
        if not host:
            raise ConfigError("STB_HOST wajib diisi (hostname/IP server STB)")
        if not _HOST_RE.match(host):
            raise ConfigError(f"STB_HOST tidak valid: {host!r}")
        user = env.get("STB_USER", "root").strip() or "root"
        if not _USER_RE.match(user):
            raise ConfigError(f"STB_USER tidak valid: {user!r}")
        # Kompatibel dengan versi lama: tidak diset -> pakai cloudflared ke host
        # yang sama; diset kosong -> koneksi langsung.
        proxy = env["STB_PROXY_HOST"].strip() if "STB_PROXY_HOST" in env else host
        if proxy and not _HOST_RE.match(proxy):
            raise ConfigError(f"STB_PROXY_HOST tidak valid: {proxy!r}")
        mode = env.get("STB_MODE", "readonly").strip().lower() or "readonly"
        if mode not in MODES:
            raise ConfigError(f"STB_MODE harus salah satu dari {MODES}, dapat {mode!r}")
        policy = env.get("STB_HOSTKEY_POLICY", "accept-new").strip() or "accept-new"
        if policy not in ("accept-new", "yes"):
            raise ConfigError("STB_HOSTKEY_POLICY harus 'accept-new' atau 'yes'")
        url = env.get("STB_ADGUARD_URL", "http://127.0.0.1:3000").rstrip("/")
        if not _URL_RE.match(url):
            raise ConfigError(f"STB_ADGUARD_URL tidak valid: {url!r}")
        d = cls()  # hanya untuk mengambil nilai default
        return cls(
            host=host,
            user=user,
            key=os.path.expanduser(env.get("STB_KEY") or d.key),
            proxy_host=proxy,
            port=_int(env, "STB_PORT", 22, 1, 65535),
            known_hosts=os.path.expanduser(env.get("STB_KNOWN_HOSTS") or d.known_hosts),
            hostkey_policy=policy,
            mode=mode,
            max_output=_int(env, "STB_MAX_OUTPUT", d.max_output, 1000, 5_000_000),
            max_timeout=_int(env, "STB_MAX_TIMEOUT", d.max_timeout, 1, 3600),
            max_write=_int(env, "STB_MAX_WRITE", d.max_write, 1, 50_000_000),
            audit_path=env.get("STB_AUDIT_LOG") or d.audit_path,
            multiplex=_bool(env, "STB_MULTIPLEX", True),
            exec_allow=_load_allowlist(env["STB_EXEC_ALLOW"]) if env.get("STB_EXEC_ALLOW") else (),
            adguard_url=url,
            adguard_user=env.get("STB_ADGUARD_USER", ""),
            adguard_password=env.get("STB_ADGUARD_PASSWORD", ""),
            adguard_conf=env.get("STB_ADGUARD_CONF") or DEFAULT_ADGUARD_CONF,
        )
