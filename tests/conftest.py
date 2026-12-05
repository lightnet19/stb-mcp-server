import asyncio
import os
import stat
import sys

import pytest

from stb_mcp_server.config import Settings
from stb_mcp_server.ssh import Result


class LocalRunner:
    """Menjalankan perintah via `sh -c` lokal (pengganti SSH) dan merekam perintahnya."""

    def __init__(self, max_output=60000):
        self.calls = []
        self.max_output = max_output

    async def run(self, command, *, timeout=30, stdin=None):
        self.calls.append(command)
        p = await asyncio.create_subprocess_exec(
            "sh",
            "-c",
            command,
            stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, err = await p.communicate(stdin)
        return Result(
            p.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace"), len(out) > self.max_output
        )


class RecordingRunner:
    """Hanya merekam perintah; selalu sukses."""

    def __init__(self, stdout="ok"):
        self.calls, self.stdin, self.stdout = [], [], stdout

    async def run(self, command, *, timeout=30, stdin=None):
        self.calls.append(command)
        self.stdin.append(stdin)
        return Result(0, self.stdout, "")


def make_settings(tmp_path, **kw):
    base = dict(
        host="stb.test",
        mode="admin",
        audit_path=str(tmp_path / "audit.jsonl"),
        known_hosts=str(tmp_path / "kh"),
        key=str(tmp_path / "key"),
        proxy_host="",
        multiplex=False,
    )
    base.update(kw)
    return Settings(**base)


@pytest.fixture
def fake_ssh(tmp_path, monkeypatch):
    """Biner `ssh` palsu di PATH: mencatat argv, lalu menjalankan perintah remote secara lokal."""
    d = tmp_path / "bin"
    d.mkdir()
    log = tmp_path / "ssh_argv.log"
    script = d / "ssh"
    script.write_text(
        "#!/bin/bash\n"
        f"printf '%s\\n' \"$*\" >> {log}\n"
        f"echo $$ > {tmp_path}/ssh.pid\n"
        "ls -l /proc/$$/fd/0 >> " + str(tmp_path / "fd0.log") + " 2>&1\n"
        'exec sh -c "${@: -1}"\n'
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{d}{os.pathsep}{os.environ['PATH']}")
    return tmp_path


def run(coro):
    return asyncio.run(coro)


PY = sys.executable
