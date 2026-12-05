import asyncio
import time

import pytest
from conftest import make_settings, run

from stb_mcp_server.ssh import SSHRunner


def test_argv_is_hardened(fake_ssh):
    r = SSHRunner(make_settings(fake_ssh, proxy_host="stb.test"))
    res = run(r.run("echo hi"))
    assert res.rc == 0 and res.stdout.strip() == "hi"
    argv = (fake_ssh / "ssh_argv.log").read_text()
    assert "BatchMode=yes" in argv and "StrictHostKeyChecking=accept-new" in argv
    assert "StrictHostKeyChecking=no" not in argv and "/dev/null" not in argv.split("UserKnownHostsFile=")[1].split()[0]
    assert "access ssh --hostname stb.test" in argv


def test_stdin_is_devnull_without_input(fake_ssh):
    run(SSHRunner(make_settings(fake_ssh)).run("true"))
    assert "/dev/null" in (fake_ssh / "fd0.log").read_text()


def test_stdin_passthrough_binary(fake_ssh):
    r = SSHRunner(make_settings(fake_ssh))
    data = b"baris1\nHERMESEOF\n'\"$(id)`x`\n"
    assert run(r.run("cat", stdin=data)).stdout.encode() == data


def test_concurrency(fake_ssh):
    r = SSHRunner(make_settings(fake_ssh))

    async def go():
        t0 = time.monotonic()
        await asyncio.gather(r.run("sleep 1"), r.run("sleep 1"), r.run("sleep 1"))
        return time.monotonic() - t0

    assert run(go()) < 2.0


def test_timeout_remote(fake_ssh):
    res = run(SSHRunner(make_settings(fake_ssh)).run("sleep 10", timeout=1))
    assert res.rc in (124, 137)


def test_truncation(fake_ssh):
    r = SSHRunner(make_settings(fake_ssh, max_output=1000))
    res = run(r.run("head -c 5000 /dev/zero | tr '\\0' x"))
    assert res.truncated and len(res.stdout) == 1000


def test_invalid_proxy_host_rejected_by_config():
    from stb_mcp_server.config import ConfigError, Settings
    with pytest.raises(ConfigError):
        Settings.from_env({"STB_HOST": "a", "STB_PROXY_HOST": "a; id"})
