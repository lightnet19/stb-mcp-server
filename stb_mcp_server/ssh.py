"""Eksekusi perintah remote lewat OpenSSH CLI, async, dengan batas waktu dan keluaran."""

import asyncio
import os
import shlex
import shutil
from dataclasses import dataclass
from typing import List, Optional, Protocol

from .config import Settings


class SSHError(RuntimeError):
    """Kegagalan transport (bukan exit code perintah remote)."""


@dataclass(frozen=True)
class Result:
    rc: int
    stdout: str
    stderr: str
    truncated: bool = False


class Runner(Protocol):
    """Antarmuka runner; dapat disuntikkan (tes memakai runner lokal/perekam)."""

    async def run(self, command: str, *, timeout: int = 30, stdin: Optional[bytes] = None) -> Result: ...


class SSHRunner:
    def __init__(self, s: Settings):
        self.s = s
        known = os.path.expanduser(s.known_hosts)
        os.makedirs(os.path.dirname(known) or ".", mode=0o700, exist_ok=True)
        base: List[str] = [
            "ssh",
            "-T",
            "-i",
            s.key,
            "-p",
            str(s.port),
            "-o",
            "BatchMode=yes",
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            "ConnectTimeout=15",
            "-o",
            "ServerAliveInterval=15",
            "-o",
            "ServerAliveCountMax=2",
            "-o",
            "LogLevel=ERROR",
            "-o",
            f"UserKnownHostsFile={known}",
            "-o",
            f"StrictHostKeyChecking={s.hostkey_policy}",
        ]
        if s.multiplex:
            cdir = f"/tmp/stbmcp-{os.getuid()}"
            os.makedirs(cdir, mode=0o700, exist_ok=True)
            base += ["-o", "ControlMaster=auto", "-o", f"ControlPath={cdir}/%C", "-o", "ControlPersist=120"]
        if s.proxy_host:
            cf = shutil.which("cloudflared") or "/usr/local/bin/cloudflared"
            base += ["-o", f"ProxyCommand={shlex.quote(cf)} access ssh --hostname {s.proxy_host}"]
        self._base = base
        self._target = f"{s.user}@{s.host}"

    async def run(self, command: str, *, timeout: int = 30, stdin: Optional[bytes] = None) -> Result:
        """Jalankan ``command`` di STB. ``timeout`` juga diberlakukan di sisi remote."""
        q = shlex.quote(command)
        remote = (
            "if command -v timeout >/dev/null 2>&1; "
            f"then exec timeout -k 5 {int(timeout)} sh -c {q}; "
            f"else exec sh -c {q}; fi"
        )
        proc = await asyncio.create_subprocess_exec(
            *self._base,
            self._target,
            remote,
            stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            out, err = await asyncio.wait_for(proc.communicate(stdin), timeout + 10)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            raise SSHError(f"timeout setelah {timeout}s (tidak ada respons dari STB)") from None
        except asyncio.CancelledError:
            proc.kill()
            raise
        cap = self.s.max_output
        return Result(
            rc=proc.returncode if proc.returncode is not None else -1,
            stdout=out[:cap].decode("utf-8", "replace"),
            stderr=err[:4000].decode("utf-8", "replace"),
            truncated=len(out) > cap,
        )
