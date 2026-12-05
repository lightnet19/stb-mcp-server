import pytest

from stb_mcp_server.config import ConfigError, Settings


def test_host_required():
    with pytest.raises(ConfigError):
        Settings.from_env({})


def test_defaults_and_proxy_compat():
    s = Settings.from_env({"STB_HOST": "a.example"})
    assert s.mode == "readonly" and s.user == "root" and s.proxy_host == "a.example"
    assert Settings.from_env({"STB_HOST": "10.0.0.5", "STB_PROXY_HOST": ""}).proxy_host == ""


@pytest.mark.parametrize("env", [
    {"STB_HOST": "a b"}, {"STB_HOST": "x;id"}, {"STB_HOST": "a", "STB_PROXY_HOST": "x y"},
    {"STB_HOST": "a", "STB_MODE": "root"}, {"STB_HOST": "a", "STB_HOSTKEY_POLICY": "no"},
    {"STB_HOST": "a", "STB_USER": "r;x"}, {"STB_HOST": "a", "STB_PORT": "99999"},
    {"STB_HOST": "a", "STB_ADGUARD_URL": "file:///etc"},
])
def test_invalid(env):
    with pytest.raises(ConfigError):
        Settings.from_env(env)


def test_allows():
    assert Settings(host="a", mode="operator").allows("readonly")
    assert not Settings(host="a", mode="operator").allows("admin")
