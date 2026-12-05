import json

import pytest
from conftest import LocalRunner, RecordingRunner, make_settings, run
from fastmcp import Client

from stb_mcp_server.server import create_server


async def call(server, name, args=None, raise_on_error=False):
    async with Client(server) as c:
        return await c.call_tool(name, args or {}, raise_on_error=raise_on_error)


def names(server):
    async def go():
        async with Client(server) as c:
            return {t.name: t for t in await c.list_tools()}

    return run(go())


# ── mode & anotasi ──
def test_modes(tmp_path):
    ro = names(create_server(make_settings(tmp_path, mode="readonly"), RecordingRunner()))
    op = names(create_server(make_settings(tmp_path, mode="operator"), RecordingRunner()))
    ad = names(create_server(make_settings(tmp_path, mode="admin"), RecordingRunner()))
    assert "stb_execute" not in ro and "stb_write_file" not in ro and "stb_docker_restart" not in ro
    assert "stb_docker_restart" in op and "stb_cleanup_root" in op and "stb_execute" not in op
    assert len(ad) == 13 and set(ro) < set(op) < set(ad)
    assert all(t.annotations is not None for t in ad.values())
    assert all(ro[n].annotations.read_only_hint for n in ro)


def test_server_version(tmp_path):
    from stb_mcp_server import __version__

    s = create_server(make_settings(tmp_path), RecordingRunner())
    assert s.version == __version__ != "4.2.7"


# ── injeksi ──
def test_write_file_is_byte_exact_and_not_injectable(tmp_path):
    target = tmp_path / "out.txt"
    marker = tmp_path / "PWNED"
    content = f"line1\nHERMESEOF\ntouch {marker}\ncat > /dev/null <<x\n'\"$(touch {marker})`touch {marker}`\n"
    s = create_server(make_settings(tmp_path), LocalRunner())
    r = run(call(s, "stb_write_file", {"path": str(target), "content": content}))
    assert not r.is_error, r.content
    assert target.read_bytes() == content.encode()
    assert not marker.exists()
    assert not list(tmp_path.glob(".stbmcp.*"))


def test_write_file_path_with_metachar(tmp_path):
    d = tmp_path / "a b; touch X"
    d.mkdir()
    s = create_server(make_settings(tmp_path), LocalRunner())
    r = run(call(s, "stb_write_file", {"path": str(d / "f.txt"), "content": "z"}))
    assert not r.is_error and (d / "f.txt").read_text() == "z" and not (tmp_path / "X").exists()


def test_write_file_backup_mode_and_symlink(tmp_path):
    real = tmp_path / "real.conf"
    real.write_text("old")
    real.chmod(0o640)
    link = tmp_path / "link.conf"
    link.symlink_to(real)
    s = create_server(make_settings(tmp_path), LocalRunner())
    r = run(call(s, "stb_write_file", {"path": str(link), "content": "new"}))
    assert not r.is_error
    assert link.is_symlink() and real.read_text() == "new" and oct(real.stat().st_mode & 0o777) == "0o640"
    baks = list(tmp_path.glob("real.conf.bak.*"))
    assert len(baks) == 1 and baks[0].read_text() == "old"


def test_write_file_limits(tmp_path):
    s = create_server(make_settings(tmp_path, max_write=10), LocalRunner())
    assert run(call(s, "stb_write_file", {"path": str(tmp_path / "x"), "content": "a" * 11})).is_error
    s = create_server(make_settings(tmp_path), LocalRunner())
    assert run(call(s, "stb_write_file", {"path": "rel", "content": "a"})).is_error
    assert run(call(s, "stb_write_file", {"path": str(tmp_path / "y"), "content": "a", "mode": "9; id"})).is_error


@pytest.mark.parametrize(
    "tool,args",
    [
        ("stb_docker_logs", {"container": "x; reboot #"}),
        ("stb_docker_restart", {"container": "$(id)"}),
        ("stb_docker_stats", {"container": "a b"}),
    ],
)
def test_container_injection_rejected(tmp_path, tool, args):
    rr = RecordingRunner()
    r = run(call(create_server(make_settings(tmp_path), rr), tool, args))
    assert r.is_error and rr.calls == []


def test_read_file_quotes_path(tmp_path):
    f = tmp_path / "a b"
    f.write_text("isi")
    s = create_server(make_settings(tmp_path), LocalRunner())
    r = run(call(s, "stb_read_file", {"path": str(f)}))
    assert not r.is_error and r.content[0].text == "isi"
    r = run(call(s, "stb_read_file", {"path": "/etc/hostname; id"}))
    assert r.is_error  # file tidak ada: exit != 0, bukan eksekusi 'id'


def test_read_file_sensitive_and_symlink(tmp_path):
    secret = tmp_path / "tls.key"
    secret.write_text("rahasia")
    link = tmp_path / "innocent.txt"
    link.symlink_to(secret)
    s = create_server(make_settings(tmp_path), LocalRunner())
    assert run(call(s, "stb_read_file", {"path": str(secret)})).is_error
    assert run(call(s, "stb_read_file", {"path": str(link)})).is_error
    r = run(call(s, "stb_read_file", {"path": str(secret), "allow_sensitive": True}))
    assert r.content[0].text == "rahasia"
    ro = create_server(make_settings(tmp_path, mode="readonly"), LocalRunner())
    assert run(call(ro, "stb_read_file", {"path": str(secret), "allow_sensitive": True})).is_error


# ── kontrak perintah ──
def test_docker_format_templates_intact(tmp_path):
    rr = RecordingRunner()
    s = create_server(make_settings(tmp_path), rr)
    run(call(s, "stb_docker_stats", {"container": "adguard"}))
    run(call(s, "stb_docker_restart", {"container": "adguard"}))
    run(call(s, "stb_docker_list", {"all": True}))
    joined = "\n".join(rr.calls)
    assert "{{.Name}}" in joined and "{{.Names}}" in joined and "{.Name}" not in joined.replace("{{.Name}}", "")
    assert "name=^/adguard$" in joined and "docker ps -a" in joined


def test_logs_lines_bounds(tmp_path):
    s = create_server(make_settings(tmp_path), RecordingRunner())
    assert run(call(s, "stb_docker_logs", {"container": "a", "lines": 501})).is_error
    assert run(call(s, "stb_docker_logs", {"container": "a", "lines": 0})).is_error


def test_cleanup_dry_run_default_and_no_destructive_cmds(tmp_path):
    rr = RecordingRunner()
    s = create_server(make_settings(tmp_path, mode="operator"), rr)
    r = run(call(s, "stb_cleanup_root"))
    assert "DRY-RUN" in r.content[0].text
    assert "prune" not in rr.calls[0] and "vacuum" not in rr.calls[0] and "apt-get clean" not in rr.calls[0]
    rr2 = RecordingRunner()
    run(
        call(
            create_server(make_settings(tmp_path, mode="operator"), rr2),
            "stb_cleanup_root",
            {"dry_run": False, "steps": ["docker_dangling"]},
        )
    )
    cmd = rr2.calls[0]
    assert "docker image prune -f" in cmd and "prune -a" not in cmd and "system prune" not in cmd
    assert "rm -rf /var/lib/apt" not in cmd
    assert run(
        call(
            create_server(make_settings(tmp_path, mode="operator"), RecordingRunner()),
            "stb_cleanup_root",
            {"steps": ["system_prune"]},
        )
    ).is_error


def test_system_info_runs(tmp_path):
    r = run(call(create_server(make_settings(tmp_path), LocalRunner()), "stb_system_info"))
    assert not r.is_error and "=== KERNEL ===" in r.content[0].text


def test_execute_requires_reason_and_denies(tmp_path):
    s = create_server(make_settings(tmp_path), RecordingRunner())
    assert run(call(s, "stb_execute", {"command": "uptime"})).is_error
    assert run(call(s, "stb_execute", {"command": "rm -rf /", "reason": "tes"})).is_error
    assert run(call(s, "stb_execute", {"command": "uptime", "reason": "cek", "timeout": 9999})).is_error
    assert not run(call(s, "stb_execute", {"command": "uptime", "reason": "cek"})).is_error


def test_errors_are_iserror(tmp_path):
    s = create_server(make_settings(tmp_path), LocalRunner())
    r = run(call(s, "stb_execute", {"command": "echo partial; exit 3", "reason": "tes"}))
    assert r.is_error and "partial" in r.content[0].text and "exit 3" in r.content[0].text


# ── AdGuard ──
def test_adguard_stats_credentials_via_stdin(tmp_path):
    payload = json.dumps(
        {
            "num_dns_queries": 100,
            "num_blocked_filtering": 25,
            "avg_processing_time": 0.004,
            "top_queried_domains": [{"a.com": 10}],
            "top_blocked_domains": [],
            "top_clients": [{"1.2.3.4": 5}],
        }
    )
    rr = RecordingRunner(stdout=payload)
    s = create_server(make_settings(tmp_path, adguard_user="adm", adguard_password='p"w\\'), rr)
    r = run(call(s, "stb_adguard_stats"))
    txt = r.content[0].text
    assert "25.0%" in txt and "4.0 ms" in txt and "a.com" in txt
    assert "adm" not in rr.calls[0] and 'p"w' not in rr.calls[0]  # kredensial tidak ada di argv
    assert rr.stdin[0] == b'user = "adm:p\\"w\\\\"\n'


def test_adguard_stats_needs_credentials(tmp_path):
    s = create_server(make_settings(tmp_path), RecordingRunner())
    assert run(call(s, "stb_adguard_stats")).is_error


def test_adguard_full_config_redacted(tmp_path):
    y = "users:\n  - name: a\n    password: $2a$10$" + "x" * 53 + "\n"
    s = create_server(make_settings(tmp_path), RecordingRunner(stdout=y))
    t = run(call(s, "stb_adguard_full_config")).content[0].text
    assert "$2a$" not in t and "password: ***" in t


# ── audit ──
def test_audit_log(tmp_path):
    s = create_server(make_settings(tmp_path), RecordingRunner())
    run(call(s, "stb_write_file", {"path": "/tmp/x", "content": "SECRET-CONTENT"}))
    run(call(s, "stb_execute", {"command": "echo password=hunter2", "reason": "uji"}))
    lines = (tmp_path / "audit.jsonl").read_text().splitlines()
    assert len(lines) == 2
    assert "SECRET-CONTENT" not in "".join(lines) and "hunter2" not in "".join(lines)
    e = json.loads(lines[0])
    assert e["tool"] == "stb_write_file" and e["args"]["content"]["bytes"] == 14 and e["ok"] is True
    assert (tmp_path / "audit.jsonl").stat().st_mode & 0o777 == 0o600


def test_execute_allowlist_enforced(tmp_path):
    rr = RecordingRunner()
    s = create_server(make_settings(tmp_path, exec_allow=("uptime", r"df -h( /)?")), rr)
    assert not run(call(s, "stb_execute", {"command": "uptime", "reason": "cek"})).is_error
    for bad in ("uptime; id", "ls /", "df -h /etc"):
        assert run(call(s, "stb_execute", {"command": bad, "reason": "cek"})).is_error
    assert rr.calls == ["uptime"]


def test_write_file_nul_and_large(tmp_path):
    s = create_server(make_settings(tmp_path, max_write=5_000_000), LocalRunner())
    nul = "a\x00b\nHERMESEOF\n\x00"
    assert not run(call(s, "stb_write_file", {"path": str(tmp_path / "n.bin"), "content": nul})).is_error
    assert (tmp_path / "n.bin").read_bytes() == nul.encode()
    big = ("baris 'x' $(y) `z`\n" * 120_000)[: 2 * 1024 * 1024]
    assert not run(call(s, "stb_write_file", {"path": str(tmp_path / "big.txt"), "content": big})).is_error
    assert (tmp_path / "big.txt").read_bytes() == big.encode() and len(big.encode()) == 2 * 1024 * 1024


# ── pemetaan error di Ctx.run (kegagalan transport & kode keluar khusus) ──
class _ScriptedRunner:
    def __init__(self, result=None, exc=None):
        self.result, self.exc = result, exc

    async def run(self, command, *, timeout=30, stdin=None):
        if self.exc:
            raise self.exc
        return self.result


@pytest.mark.parametrize(
    "res,exc,needle",
    [
        (None, "ssh", "timeout setelah"),
        ("rc255", None, "koneksi SSH gagal: Permission denied"),
        ("rc124", None, "melebihi batas waktu"),
        ("rc137", None, "melebihi batas waktu"),
        ("rc3", None, "exit 3"),
        (None, "boom", "kesalahan internal: RuntimeError"),
    ],
)
def test_error_mapping(tmp_path, res, exc, needle):
    from stb_mcp_server.ssh import Result, SSHError

    results = {
        "rc255": Result(255, "", "Permission denied"),
        "rc124": Result(124, "", ""),
        "rc137": Result(137, "", ""),
        "rc3": Result(3, "sebagian", "err"),
    }
    exception = {"ssh": SSHError("timeout setelah 5s"), "boom": RuntimeError("rahasia internal")}.get(exc)
    s = create_server(make_settings(tmp_path), _ScriptedRunner(results.get(res), exception))
    r = run(call(s, "stb_system_info"))
    text = r.content[0].text
    assert r.is_error and needle in text
    assert "rahasia internal" not in text  # detail exception internal tidak bocor ke klien


def test_truncated_output_is_marked(tmp_path):
    from stb_mcp_server.ssh import Result

    s = create_server(make_settings(tmp_path, max_output=1000), _ScriptedRunner(Result(0, "x" * 1000, "", True)))
    text = run(call(s, "stb_system_info")).content[0].text
    assert "dipotong" in text and "1000 byte" in text
