# Hardening sisi STB dan sisi server MCP

STB MCP Server hanya sekuat akun SSH yang dipakainya. Pengaman di kode (mode, denylist, redaksi) adalah lapisan
tambahan; **batas keamanan sesungguhnya** ada di dokumen ini. Terapkan dari atas ke bawah.

## 1. Akun dan kunci khusus agen

Jangan memakai kunci pribadi Anda. Buat kunci khusus di mesin yang menjalankan server MCP:

```bash
ssh-keygen -t ed25519 -N '' -C mcp-agent -f ~/.ssh/stb_agent
```

Di STB, pasang di `authorized_keys` **dengan batasan**:

```
restrict,from="IP.mesin.agen",pty ssh-ed25519 AAAA… mcp-agent
```

- `restrict` mematikan port/agent/X11 forwarding dan PTY; tambahkan `pty` hanya bila dibutuhkan (server ini memakai `ssh -T`, jadi tidak perlu).
- Hapus kunci lama yang pernah dipakai versi 0.1.x dari `authorized_keys` setelah kunci baru berfungsi.
- Bila STB di balik Cloudflare Tunnel, `from=` akan melihat IP `cloudflared` (biasanya `127.0.0.1`); pembatasan sebenarnya ada di Cloudflare Access (bagian 3).

## 2. User non-root

Pakai user `mcp` biasa, bukan `root`, untuk mode `readonly`/`operator`:

```bash
sudo adduser --disabled-password --gecos '' mcp
sudo usermod -aG docker mcp      # PERHATIAN: grup docker setara root (bisa mount / ke container)
```

Karena grup `docker` setara root, tetap pilih `STB_MODE` serendah mungkin. Bila hanya perlu membaca,
alternatifnya `docker-socket-proxy` read-only atau `sudoers` terbatas:

```
# /etc/sudoers.d/mcp
mcp ALL=(root) NOPASSWD: /usr/bin/systemctl restart casaos*, /usr/bin/journalctl *, /usr/bin/apt-get clean
```

Lalu set `STB_USER=mcp`. Perintah yang perlu root harus diberi `sudo` dan masuk ke `sudoers` di atas.
Tool bawaan berasumsi hak yang cukup untuk `docker`, `journalctl`, dan pembacaan berkas aplikasi; sesuaikan.

## 3. Lindungi endpoint SSH di internet (Cloudflare Access)

Tunnel saja **tidak** memberi autentikasi. Tambahkan Access Application untuk hostname SSH dengan policy yang mensyaratkan identitas
atau *service token*. Untuk proses otomatis (server MCP), pakai service token:

```bash
export TUNNEL_SERVICE_TOKEN_ID=…  TUNNEL_SERVICE_TOKEN_SECRET=…   # di file env instance, bukan di repo
```

Uji dari mesin tanpa login: `cloudflared access ssh --hostname <host>` harus **ditolak**.
Untuk koneksi LAN/VPN, kosongkan `STB_PROXY_HOST` dan pakai `STB_HOSTKEY_POLICY=yes` (bagian 5).

## 4. sshd di STB

```
# /etc/ssh/sshd_config.d/10-mcp.conf
PermitRootLogin prohibit-password      # atau 'no' bila memakai user mcp
PasswordAuthentication no
KbdInteractiveAuthentication no
AllowUsers mcp                         # sesuaikan
MaxAuthTries 3
```

Periksa log secara berkala: `journalctl -u ssh --since "7 days ago" | grep -E 'Accepted|Failed'` dan `last -a`.

## 5. Verifikasi host key

Default `STB_HOSTKEY_POLICY=accept-new` (trust-on-first-use): kunci host pertama diterima otomatis, perubahan berikutnya ditolak.
Untuk produksi, ambil sidik jari lewat jalur tepercaya lalu wajibkan:

```bash
# di STB (atau konsol fisik):
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
# di mesin agen, setelah mencocokkan sidik jari:
ssh-keyscan -t ed25519 stb.example.com >> ~/.config/stb-mcp/known_hosts
export STB_HOSTKEY_POLICY=yes
```

## 6. Mode dan allowlist di sisi MCP

| Kebutuhan | Pengaturan |
|---|---|
| Hanya memantau | `STB_MODE=readonly` (default) |
| Boleh restart container & membersihkan disk | `STB_MODE=operator` |
| Boleh menulis file dan menjalankan perintah | `STB_MODE=admin` — idealnya di instance terpisah |
| Membatasi `stb_execute` ke perintah tertentu | `STB_EXEC_ALLOW=/path/allow.txt` |

Contoh `allow.txt` (satu regex per baris; dicocokkan **penuh**; operator `; & | \` $( > <` selalu ditolak saat allowlist aktif):

```
# diagnostik aman
uptime
df -h( /)?
free -h
systemctl status [a-z0-9@._-]+
docker ps( -a)?
```

Denylist `stb_execute` (`rm -rf /`, `mkfs`, `reboot`, …) hanya jaring pengaman dan mudah dielakkan; jangan diandalkan.

## 7. Audit dan rahasia

- Audit log: `~/.local/state/stb-mcp/audit.jsonl` (izin 0600, rotasi 10 MB). Tinjau setelah sesi `admin`.
- File env instance (`.stb1.env`) berisi kredensial: izin `chmod 600`, sudah di-gitignore, jangan dibagikan.
- Rahasia yang pernah terekspos (kunci, password AdGuard) harus **dirotasi**, bukan hanya dihapus dari repo.
