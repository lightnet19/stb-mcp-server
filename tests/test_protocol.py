import json
import os
import subprocess

from conftest import PY


def _talk(env_extra, messages, timeout=20):
    """Kirim pesan seperti klien nyata: stdin tetap terbuka sampai semua balasan (berdasar id) diterima."""
    import select
    import time

    env = {**os.environ, **env_extra}
    p = subprocess.Popen(
        [PY, "-m", "stb_mcp_server"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        text=True,
    )
    want = {m["id"] for m in messages if "id" in m}
    got = []
    try:
        for m in messages:
            p.stdin.write(json.dumps(m) + "\n")
            p.stdin.flush()
        deadline = time.monotonic() + timeout
        while want - {g["id"] for g in got} and time.monotonic() < deadline:
            r, _, _ = select.select([p.stdout], [], [], 0.5)
            if r:
                line = p.stdout.readline()
                if not line:
                    break
                got.append(json.loads(line))
    finally:
        p.terminate()
        try:
            _, err = p.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
            _, err = p.communicate()
    return got, err, p.returncode


INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}},
}
NOTIF = {"jsonrpc": "2.0", "method": "notifications/initialized"}


def test_stdio_handshake_and_tools(tmp_path):
    from stb_mcp_server import __version__

    msgs, err, _ = _talk(
        {
            "STB_HOST": "stb.test",
            "STB_MODE": "operator",
            "STB_AUDIT_LOG": "off",
            "STB_KNOWN_HOSTS": str(tmp_path / "kh"),
        },
        [INIT, NOTIF, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}],
    )
    assert (
        msgs[0]["result"]["serverInfo"] == {"name": "stb-mcp-server", "version": __version__}
        or msgs[0]["result"]["serverInfo"]["version"] == __version__
    )
    tools = {t["name"] for t in msgs[1]["result"]["tools"]}
    assert "stb_execute" not in tools and "stb_docker_restart" in tools and len(tools) == 11
    assert "mode=operator" in err


def test_missing_host_fails_fast_with_message():
    env = {k: v for k, v in os.environ.items() if not k.startswith("STB_")}
    p = subprocess.run([PY, "-m", "stb_mcp_server"], env=env, capture_output=True, text=True, timeout=20, input="")
    assert p.returncode == 2 and "STB_HOST" in p.stderr


def test_ping_answered_while_calls_in_flight(fake_ssh):
    """KP dokumen 1.1: dua panggilan lambat + ping; ping harus dijawab cepat (event loop tidak terblokir)."""
    import select
    import time

    env = {
        **os.environ,
        "STB_HOST": "stb.test",
        "STB_MODE": "admin",
        "STB_PROXY_HOST": "",
        "STB_MULTIPLEX": "0",
        "STB_AUDIT_LOG": "off",
        "STB_KNOWN_HOSTS": str(fake_ssh / "kh"),
    }
    p = subprocess.Popen(
        [PY, "-m", "stb_mcp_server"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
        text=True,
    )

    def send(m):
        p.stdin.write(json.dumps(m) + "\n")
        p.stdin.flush()

    def recv(t=15):
        r, _, _ = select.select([p.stdout], [], [], t)
        return json.loads(p.stdout.readline()) if r else None

    send(INIT)
    recv()
    send(NOTIF)
    for i in (3, 4):
        send(
            {
                "jsonrpc": "2.0",
                "id": i,
                "method": "tools/call",
                "params": {"name": "stb_execute", "arguments": {"command": "sleep 2", "reason": "uji ping"}},
            }
        )
    time.sleep(0.5)
    t0 = time.monotonic()
    send({"jsonrpc": "2.0", "id": 5, "method": "ping"})
    first = recv()
    dt = time.monotonic() - t0
    done = {first["id"]} | {recv()["id"] for _ in range(2)}
    p.kill()
    assert first["id"] == 5 and dt < 0.5, (first, dt)
    assert done == {3, 4, 5}
