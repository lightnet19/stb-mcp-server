import json
import os
import subprocess

from conftest import PY


def _talk(env_extra, messages, timeout=20):
    env = {**os.environ, **env_extra}
    p = subprocess.Popen([PY, "-m", "stb_mcp_server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, env=env, text=True)
    out, err = p.communicate("\n".join(json.dumps(m) for m in messages) + "\n", timeout=timeout)
    return [json.loads(ln) for ln in out.splitlines() if ln.strip()], err, p.returncode


INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
NOTIF = {"jsonrpc": "2.0", "method": "notifications/initialized"}


def test_stdio_handshake_and_tools(tmp_path):
    from stb_mcp_server import __version__
    msgs, err, _ = _talk({"STB_HOST": "stb.test", "STB_MODE": "operator", "STB_AUDIT_LOG": "off",
                          "STB_KNOWN_HOSTS": str(tmp_path / "kh")},
                         [INIT, NOTIF, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}])
    assert msgs[0]["result"]["serverInfo"] == {"name": "stb-mcp-server", "version": __version__} or \
        msgs[0]["result"]["serverInfo"]["version"] == __version__
    tools = {t["name"] for t in msgs[1]["result"]["tools"]}
    assert "stb_execute" not in tools and "stb_docker_restart" in tools and len(tools) == 11
    assert "mode=operator" in err


def test_missing_host_fails_fast_with_message():
    env = {k: v for k, v in os.environ.items() if not k.startswith("STB_")}
    p = subprocess.run([PY, "-m", "stb_mcp_server"], env=env, capture_output=True, text=True, timeout=20, input="")
    assert p.returncode == 2 and "STB_HOST" in p.stderr
