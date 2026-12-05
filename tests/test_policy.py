import pytest
from fastmcp.exceptions import ToolError

from stb_mcp_server import policy


@pytest.mark.parametrize("bad", ["", "x; reboot", "a b", "$(id)", "-rf", "a" * 129, "x\nx", "`id`"])
def test_container_rejects(bad):
    with pytest.raises(ToolError):
        policy.container_name(bad)


@pytest.mark.parametrize("ok", ["adguard-home", "n8n", "a.b_c-1", "A" * 128])
def test_container_accepts(ok):
    assert policy.container_name(ok) == ok


def test_abs_path():
    assert policy.abs_path("/a/b/../c//d") == "/a/c/d"
    for bad in ["", "rel/x", "/a\x00b"]:
        with pytest.raises(ToolError):
            policy.abs_path(bad)


@pytest.mark.parametrize(
    "p",
    [
        "/etc/shadow",
        "/etc/shadow-",
        "/root/.ssh/id_ed25519",
        "/home/u/.ssh/authorized_keys",
        "/x/server.pem",
        "/x/tls.key",
        "/etc/ssl/private/a",
        "/tmp/../etc/shadow",
        "/proc/1/environ",
    ],
)
def test_sensitive(p):
    assert policy.is_sensitive(p)


@pytest.mark.parametrize("p", ["/etc/hostname", "/var/log/syslog", "/DATA/AppData/x/config.yaml"])
def test_not_sensitive(p):
    assert not policy.is_sensitive(p)


def test_redact_yaml_and_pem():
    text = (
        "users:\n  - name: admin\n    password: $2a$10$" + "a" * 53 + "\n"
        "tls:\n  private_key: |\n    -----BEGIN PRIVATE KEY-----\n    MIIEabc\n    -----END PRIVATE KEY-----\n"
        "api_key = abcdef\nratelimit: 20\nupstream_dns:\n  - 1.1.1.1\n"
    )
    out = policy.redact(text)
    assert "$2a$" not in out and "MIIE" not in out and "BEGIN" not in out and "abcdef" not in out
    assert "ratelimit: 20" in out and "1.1.1.1" in out and "name: admin" in out


@pytest.mark.parametrize(
    "cmd",
    [
        "rm -rf /",
        "rm -rf /*",
        "sudo rm -fr / ",
        "mkfs.ext4 /dev/sda1",
        "dd if=/dev/zero of=/dev/mmcblk0",
        "reboot",
        "echo x > /dev/sda",
        ":(){ :|:& };:",
    ],
)
def test_exec_denied(cmd):
    with pytest.raises(ToolError):
        policy.check_exec(cmd)


@pytest.mark.parametrize("cmd", ["uptime", "rm -rf /tmp/foo", "ls /", "docker ps", "rm file.txt"])
def test_exec_allowed(cmd):
    policy.check_exec(cmd)


@pytest.mark.parametrize(
    "t,secret",
    [
        ("echo password=hunter2 && ls", "hunter2"),
        ("mysql --password hunter2 -e x", "hunter2"),
        ("curl -H 'token: abc123' x", "abc123"),
        ("docker logs: api_key=ZZZ9", "ZZZ9"),
    ],
)
def test_redact_inline(t, secret):
    assert secret not in policy.redact(t)


# ── allowlist ──
ALLOW = [r"uptime", r"df -h( /)?", r"systemctl status [a-z0-9@._-]+"]


@pytest.mark.parametrize("cmd", ["uptime", "df -h", "df -h /", "systemctl status ssh", "  uptime  "])
def test_allowlist_accepts(cmd):
    policy.check_allowlist(cmd, ALLOW)


@pytest.mark.parametrize(
    "cmd",
    [
        "uptime; id",
        "uptime && id",
        "uptime | cat",
        "uptime $(id)",
        "uptime `id`",
        "uptime\nid",
        "uptime > /etc/x",
        "ls",
        "df -h /etc",
        "xuptime",
        "systemctl status a b",
        "uptime ${X}",
    ],
)
def test_allowlist_rejects(cmd):
    with pytest.raises(ToolError):
        policy.check_allowlist(cmd, ALLOW)


def test_allowlist_empty_means_off():
    policy.check_allowlist("anything; id", [])


# ── properti: quoting selalu mengembalikan argumen asli ke shell ──
def test_quote_roundtrip_property():
    import subprocess

    from hypothesis import HealthCheck, given, settings
    from hypothesis import strategies as st

    @settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    @given(st.text(alphabet=st.characters(blacklist_characters="\x00", blacklist_categories=("Cs",)), max_size=60))
    def check(s):
        out = subprocess.run(["sh", "-c", f"printf %s {policy.q(s)}"], capture_output=True, check=True).stdout
        assert out == s.encode()

    check()
