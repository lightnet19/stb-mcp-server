"""Integrasi dengan OpenSSH sungguhan (sshd lokal di port acak). Dilewati bila sshd tidak ada."""

import asyncio
import os
import shutil
import socket
import subprocess
import time

import pytest
from conftest import make_settings, run
from fastmcp import Client

from stb_mcp_server.server import create_server
from stb_mcp_server.ssh import SSHRunner

SSHD = shutil.which("sshd") or ("/usr/sbin/sshd" if os.path.exists("/usr/sbin/sshd") else None)
pytestmark = pytest.mark.skipif(not (SSHD and shutil.which("ssh-keygen")), reason="OpenSSH tidak terpasang")


@pytest.fixture
def sshd(tmp_path):
    for n in ("hostkey", "client"):
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(tmp_path / n)], check=True)
    (tmp_path / "authorized_keys").write_text((tmp_path / "client.pub").read_text())
    (tmp_path / "authorized_keys").chmod(0o600)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    (tmp_path / "sshd_config").write_text(
        f"Port {port}\nListenAddress 127.0.0.1\nHostKey {tmp_path}/hostkey\n"
        f"AuthorizedKeysFile {tmp_path}/authorized_keys\nPidFile {tmp_path}/pid\n"
        "PermitRootLogin yes\nPasswordAuthentication no\nStrictModes no\nUsePAM no\n"
    )
    os.makedirs("/run/sshd", exist_ok=True)
    p = subprocess.Popen([SSHD, "-D", "-e", "-f", str(tmp_path / "sshd_config")], stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield make_settings(
        tmp_path, host="127.0.0.1", port=port, key=str(tmp_path / "client"), user=os.environ.get("USER") or "root"
    )
    p.terminate()
    p.wait()


def test_real_ssh_roundtrip(sshd, tmp_path):
    r = SSHRunner(sshd)
    out = run(r.run("printf '%s|' 'a b' \"x'y\" '$HOME'"))
    assert out.stdout == "a b|x'y|$HOME|"
    assert run(r.run("cat | wc -c", stdin=b"HERMESEOF\n'\"`$(id)\n")).stdout.strip() == "19"
    assert run(r.run("sleep 8", timeout=1)).rc in (124, 137)
    assert run(r.run("true")).rc == 0 and (tmp_path / "kh").exists()


def test_real_ssh_wrong_key_is_error(sshd, tmp_path):
    bad = make_settings(tmp_path, host=sshd.host, port=sshd.port, key=str(tmp_path / "hostkey"), user=sshd.user)
    assert run(SSHRunner(bad).run("echo x")).rc == 255


def test_real_ssh_hostkey_change_is_rejected(sshd, tmp_path):
    r = SSHRunner(sshd)
    assert run(r.run("true")).rc == 0
    fake = "AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SSZSNk4EqQMKfSSZ0aGmQvvhAPtx3ucE"
    (tmp_path / "kh").write_text(f"[127.0.0.1]:{sshd.port} ssh-ed25519 {fake}\n")
    assert run(SSHRunner(sshd).run("true")).rc == 255  # kunci host berbeda -> ditolak


def test_real_ssh_write_file_full_stack(sshd, tmp_path):
    payload = f"a\nHERMESEOF\ntouch {tmp_path}/PWNED\n"
    server = create_server(sshd)

    async def go():
        async with Client(server) as c:
            return await c.call_tool(
                "stb_write_file", {"path": str(tmp_path / "w.txt"), "content": payload}, raise_on_error=False
            )

    res = run(go())
    assert not res.is_error and (tmp_path / "w.txt").read_text() == payload and not (tmp_path / "PWNED").exists()


def test_real_ssh_remote_process_is_killed_on_timeout(sshd, tmp_path):
    pidfile = tmp_path / "child.pid"
    res = run(SSHRunner(sshd).run(f"echo $$ > {pidfile}; exec sleep 60", timeout=2))
    assert res.rc in (124, 137)
    pid = int(pidfile.read_text())
    time.sleep(0.5)
    assert not os.path.exists(f"/proc/{pid}"), "proses di sisi remote masih hidup setelah timeout"


def test_real_ssh_multiplex_reuses_connection(sshd, tmp_path):
    s = make_settings(tmp_path, host=sshd.host, port=sshd.port, key=sshd.key, user=sshd.user, multiplex=True)
    r = SSHRunner(s)
    try:
        for i in range(3):
            res = run(asyncio.wait_for(r.run(f"echo mux{i}"), 20))  # tidak boleh menggantung di pipe master
            assert res.stdout.strip() == f"mux{i}"
        out = run(r.run("cat | wc -c", stdin=b"abc"))
        assert out.stdout.strip() == "3"
    finally:
        base = [a for a in r._base if a != "-T"]
        subprocess.run([*base, "-O", "exit", r._target], capture_output=True, timeout=10)
