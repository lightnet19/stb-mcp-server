# STB MCP Server

> mcp-name: io.github.lightnet19/stb-mcp-server

[![MCP Registry](https://img.shields.io/static/v1?label=MCP%20Registry&message=io.github.lightnet19%2Fstb-mcp-server&color=blue)](https://registry.modelcontextprotocol.io/v0/servers?search=stb-mcp-server)
[![PyPI version](https://img.shields.io/pypi/v/stb-mcp-server.svg)](https://pypi.org/project/stb-mcp-server/)

**English** · [Bahasa Indonesia](https://github.com/lightnet19/stb-mcp-server/blob/main/README.id.md)

An MCP server for managing an STB home server (Amlogic S9xx / Armbian) over SSH — optionally through a Cloudflare
Tunnel — with tools for system info, Docker, AdGuard Home, and CasaOS. Built for
[Hermes Agent](https://hermes-agent.nousresearch.com) and any MCP client that supports the stdio transport.
By [Fuad Al Fajri](https://github.com/lightnet19).

> ⚠️ **This server gives an LLM access to your machine.** Read the [Security model](#security-model). It is
> **read-only by default**; write and command-execution abilities must be enabled deliberately via `STB_MODE`.

## Tools

| Tool | Min. mode | What it does |
|------|:--------:|--------------|
| `stb_system_info` | readonly | OS, kernel, CPU, RAM, disk, uptime, load, temperature of every thermal zone |
| `stb_casaos_status` | readonly | CasaOS systemd service status + version |
| `stb_docker_list` | readonly | List containers (`all=true` includes stopped ones) |
| `stb_docker_logs` | readonly | Container logs (1–500 lines, secrets redacted) |
| `stb_docker_stats` | readonly | Container CPU/RAM usage |
| `stb_read_file` | readonly | Read a file (sensitive paths refused, secrets redacted) |
| `stb_adguard_config` | readonly | Key AdGuard Home parameters |
| `stb_adguard_full_config` | readonly | Whole AdGuard YAML (passwords/tokens/private keys redacted) |
| `stb_adguard_stats` | readonly | DNS statistics summary via the API (needs `STB_ADGUARD_*`) |
| `stb_docker_restart` | operator | Restart a container |
| `stb_cleanup_root` | operator | Selective cleanup; **dry-run by default** |
| `stb_write_file` | admin | Atomic file write with automatic backup |
| `stb_execute` | admin | Run a shell command (requires `reason`, recorded in the audit log) |

Tools above the active mode are **not registered at all** — the LLM never sees them. Every tool carries MCP
annotations (`readOnlyHint` / `destructiveHint`) so clients can apply automatic approval policies.

## Installation

Requirements: Python ≥ 3.11, an OpenSSH client, an SSH key with access to the STB, and `cloudflared` on `PATH`
if you connect through a Cloudflare Tunnel.

```bash
pip install stb-mcp-server            # or: uvx stb-mcp-server
```

From source:

```bash
git clone https://github.com/lightnet19/stb-mcp-server && cd stb-mcp-server
python3 -m venv venv && source venv/bin/activate
pip install -e ".[dev]"
```

### MCP client configuration

```jsonc
// Claude Desktop / Claude Code / Cursor (mcpServers)
{
  "stb": {
    "command": "uvx",
    "args": ["stb-mcp-server"],
    "env": { "STB_HOST": "stb.example.com", "STB_KEY": "/home/me/.ssh/stb_agent", "STB_MODE": "readonly" }
  }
}
```

Hermes Agent: `hermes mcp add stb --command "$(pwd)/run.sh"` (reads `.stb1.env`).

## Configuration (environment)

| Variable | Default | Description |
|----------|---------|-------------|
| `STB_HOST` | — **required** | STB hostname / IP |
| `STB_KEY` | `~/.ssh/id_ed25519` | SSH private key (an agent-only key is recommended) |
| `STB_USER` | `root` | SSH user |
| `STB_PORT` | `22` | SSH port |
| `STB_MODE` | `readonly` | `readonly` \| `operator` \| `admin` |
| `STB_PROXY_HOST` | = `STB_HOST` | Host for `cloudflared access ssh`. **Set empty** (`STB_PROXY_HOST=`) for a direct LAN/VPN connection |
| `STB_HOSTKEY_POLICY` | `accept-new` | `accept-new` (trust on first use) or `yes` (host key must already be in known_hosts) |
| `STB_KNOWN_HOSTS` | `~/.config/stb-mcp/known_hosts` | known_hosts file dedicated to this server |
| `STB_MULTIPLEX` | `true` | SSH ControlMaster: reuse connections (much faster through Cloudflare). `0` disables it |
| `STB_EXEC_ALLOW` | — | Regex allowlist file (one per line) for `stb_execute`; see [docs/hardening.md](https://github.com/lightnet19/stb-mcp-server/blob/main/docs/hardening.md) |
| `STB_MAX_OUTPUT` | `60000` | Maximum output bytes per call |
| `STB_MAX_TIMEOUT` | `120` | Maximum timeout (seconds) |
| `STB_MAX_WRITE` | `1000000` | Maximum bytes for `stb_write_file` |
| `STB_AUDIT_LOG` | `~/.local/state/stb-mcp/audit.jsonl` | `off` disables it |
| `STB_ADGUARD_URL` | `http://127.0.0.1:3000` | AdGuard panel URL **as seen from the STB** |
| `STB_ADGUARD_USER` / `STB_ADGUARD_PASSWORD` | — | Panel credentials (plaintext password) for `stb_adguard_stats` |
| `STB_ADGUARD_CONF` | standard CasaOS path | Location of `AdGuardHome.yaml` |

> `STB_HOST` is required and there is no built-in default host. The server exits with a clear message (exit code 2)
> when the configuration is invalid.

### Multiple hosts

Register one MCP instance per STB, each with its own env file (`.stb1.env`, `.stb2.env`, … — all git-ignored):

```bash
# .stb2.env — STB2 over LAN/VPN, no proxy
STB_HOST=10.0.0.5
STB_KEY=/home/me/.ssh/stb2_agent
STB_PROXY_HOST=
STB_MODE=operator
```

```bash
STB_ENV_FILE=/path/.stb2.env hermes mcp add stb2 --command "/path/stb-mcp-server/run.sh"
```

## Security model

Data coming back from the STB (logs, file contents, DNS domain names) enters the LLM's context, and that text can
carry *prompt injection*. Therefore:

1. **Least privilege.** Start with `readonly`. Move to `operator`/`admin` only when needed, ideally in a separate instance.
2. **Agent-only key** in the STB's `authorized_keys` with restrictions, e.g.
   `restrict,from="AGENT.IP" ssh-ed25519 AAAA… mcp-agent`; consider a non-root user with a limited `sudoers`.
3. **Protect the SSH endpoint.** Put Cloudflare Access (service token) in front of the SSH hostname — a public tunnel alone is not authentication.
4. **Host keys are verified** (`accept-new` or `yes`); `StrictHostKeyChecking=no` is never used. Note that with
   multiplexing (`STB_MULTIPLEX`) an already-open connection is reused without re-checking the host key until it expires.
5. **No shell interpolation.** Arguments are validated/quoted, file content travels over stdin, container names are strictly validated.
6. **Redaction and denylist.** Passwords, tokens, bcrypt hashes, and private keys are redacted from tool output;
   `stb_read_file` refuses sensitive paths (including via symlinks). This is *best effort*, not a guarantee.
7. **`stb_execute` safety net** rejects obviously destructive patterns (`rm -rf /`, `mkfs`, `dd of=/dev/…`, `reboot`).
   It is a safety net, **not a security boundary**: it is easy to bypass. The real boundaries are the mode, the SSH key,
   and the privileges of the SSH user on the STB.
8. **Audit log** (JSONL, mode 0600) records every call; arguments are redacted and file `content` is logged only as a hash.

STB-side deployment guide (restricted keys, non-root user, Cloudflare Access, `sshd`; written in Indonesian):
[docs/hardening.md](https://github.com/lightnet19/stb-mcp-server/blob/main/docs/hardening.md). To report a vulnerability, see [SECURITY.md](https://github.com/lightnet19/stb-mcp-server/blob/main/SECURITY.md).

## How it works

```
[MCP client] ─stdio→ [stb-mcp-server] ─ssh (optionally via cloudflared)→ [STB]
```

It drives the OpenSSH CLI (so `ssh_config`, ssh-agent, and FIDO keys keep working) asynchronously, so parallel calls
do not block each other. Timeouts are also enforced on the STB side (`timeout -k`), so processes are not left behind.
If the MCP client cancels a call, the local `ssh` process is stopped, but the command on the STB runs until its own
`timeout` expires.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `koneksi SSH gagal: Permission denied` (SSH connection failed) | Wrong `STB_KEY`, or the key is not in the STB's `authorized_keys`. `BatchMode` is on, so passphrase-protected keys must be loaded into ssh-agent |
| `Host key verification failed` | The STB's host key changed (reinstall?) or `STB_HOSTKEY_POLICY=yes` without an entry in `STB_KNOWN_HOSTS`. Verify the fingerprint, then remove the stale entry from this server's known_hosts file |
| `cloudflared` not found / connection hangs | Install `cloudflared` on `PATH`. For a direct (LAN/VPN) connection set `STB_PROXY_HOST=` (empty) |
| `stb_execute` / `stb_write_file` do not appear | The default mode is `readonly`. Set `STB_MODE=admin` in the instance's env file |
| `STB_HOST wajib diisi` (required) at startup | The env variables did not reach the process; check `.stb1.env` and the `run.sh` wrapper |
| `stb_adguard_stats`: credentials not set | Set `STB_ADGUARD_USER` / `STB_ADGUARD_PASSWORD` (the panel's plaintext password), and `STB_ADGUARD_URL` if the port is not 3000 |
| A container does not see an updated config file | `stb_write_file` replaces the inode; files bind-mounted one by one need a container restart |

> Error messages and tool descriptions are currently in Indonesian; the tool names and parameters are in English.

## Project structure

```
stb_mcp_server/
├── config.py   # Settings from env + validation
├── ssh.py      # async SSHRunner (BatchMode, host key, timeout, output limit)
├── policy.py   # validators, path denylist, redaction, exec safety net
├── audit.py    # JSONL audit log
├── core.py     # Ctx + tool decorator (mode, annotations, audit, error → isError)
├── server.py   # create_server() + main()
└── tools/      # system, docker, files, adguard, shell
docs/           # hardening.md
tests/          # unit, command contract, property (hypothesis), stdio protocol, real-sshd integration
```

## Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check . && mypy && pytest -q   # pytest enforces ≥ 85% coverage
```

See [CONTRIBUTING.md](https://github.com/lightnet19/stb-mcp-server/blob/main/CONTRIBUTING.md) and [CHANGELOG.md](https://github.com/lightnet19/stb-mcp-server/blob/main/CHANGELOG.md). License: MIT.
