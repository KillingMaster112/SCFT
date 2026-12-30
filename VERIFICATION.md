## v1.4 — `/vless-enc` + outbound Auto (2026-12-30, VPS `16.178.139.208`)

- `python3 -m unittest discover -s tests` → 9 test OK.
- `scft render` → `xray -test` OK. `xray.json`: inbound `vless-enc` (127.0.0.1:10008,
  `decryption: mlkem768x25519plus.native.600s…`), outbound `direct` (sockopt `UseIP` +
  happyEyeballs) dan `direct-udp` (`UseIPv4v6`), rule `udp → direct-udp` setelah rule blokir
  CIDR privat. `scft.conf`: `location /vless-enc` + `location /.well-known/acme-challenge/`;
  `nginx -t` OK; `ss -lntp` menunjukkan xray di 10008 dan nginx di 80/443.
- e2e klien Xray 26.11.9 dengan `encryption=<ENC KEY>`: WS lewat nginx :80 dan WSS :443 →
  `http://example.com/` 577 byte (rc 0). Klien tanpa kunci (`encryption=none`) ke inbound yang
  sama ditolak (curl rc 52).

# Verifikasi

## v1.0.0 — diuji di container Ubuntu 24.04 bersystemd (`scft`)

Instalasi dijalankan dengan perintah yang sama seperti pengguna:
`curl -fsSL https://raw.githubusercontent.com/KillingMaster112/SCFT/main/install.sh -o /root/i.sh && bash /root/i.sh --self-signed --ns-domain ns.test.local`

| Uji | Hasil |
|---|---|
| `install.sh` 9 langkah | selesai `rc=0`, ringkasan `selesai — tanpa lisensi, tanpa expiry` |
| Unit aktif | `scft-dropbear`, `scft-sshws`, `scft-xray`, `scft-udpgw`, `scft-zivpn`, `scft-udpcustom`, `scft-dnstt`, `nginx` semua `active`; `systemctl --failed` kosong |
| `xray -test` | `Configuration OK` (setelah `encryption` per-user di VLESS dihapus — Xray 26.x menolaknya) |
| SSH langsung | `sshpass ssh -p 143 budi@127.0.0.1 "echo SSH_OK $(whoami)"` → `SSH_OK budi` |
| SSH-WS (nginx 80 `/ssh` dan 8880) | `101 Switching Protocols`, frame pertama `SSH-2.0-dropbear_2022.83` + KEXINIT |
| Xray WS `/vless` (nginx 80) | `101 Switching Protocols` |
| TLS 443 | nginx `listen 443 ssl http2;` (kompatibel nginx 1.24; direktif `http2 on;` ditolak) |
| nginx `-t` | `syntax is ok / test is successful` |
| SlowDNS dnstt | unit `active`, `dnstt-server` memegang `*:53` (UDP) setelah stub `systemd-resolved` dimatikan; `getent hosts github.com` tetap jalan setelah `/etc/resolv.conf` dialihkan |
| `scft add budi 30` | akun dibuat, password + UUID keluar, 3 klien di `xray.json` |
| `scft expire` | akun bertanggal lewat → status `expired`, `/etc/shadow` jadi `!$y$…` (terkunci), klien dihapus dari `xray.json` (3 → 0) |
| `scft renew budi 30` | status `aktif`, klien kembali di `xray.json` (0 → 3) |
| Pemasangan ulang di atas instalasi lama | berhasil setelah layanan dihentikan sebelum ganti biner (`Text file busy`) dan bundel deps dipindah ke `/opt/.scft-deps` (user `_apt` tidak bisa baca `/root`) |

## v0.1 — inventaris vendor

- Installer vendor 1FORCR NEXUS berjalan sampai selesai di VPS Ubuntu 24.04 amd64 (`syd.lelet.us.ci`,
  `16.178.139.208`) pada 2026-12-28 15:39-15:54 WIB; layar akhir `INSTALL SELESAI V.1FSC.225`;
  license guard `lease-fresh`. (Hanya relevan sebagai asal-usul biner; SCFT tidak memakai lisensi.)

## v1.0.0 — uji produksi di VPS `16.178.139.208` (`syd.lelet.us.ci`), Ubuntu 24.04 amd64, 2026-12-28

SC 1FORCR NEXUS dihapus lebih dulu (unit, timer, drop-in, xray.service, nginx conf, haproxy hook, `/opt/sc-1forcr`, `/usr/local/lib/sc-1forcr`, sisa aturan iptables/ip6tables), lalu SCFT dipasang penuh langsung di host (bukan container) memakai `install.sh` dari GitHub.

| Uji | Hasil |
|---|---|
| Unit `scft-*` + `nginx` | semua `active`, `systemctl --failed` kosong, tidak ada entri `err` di journal 30 menit terakhir |
| Semua URL di `install.sh`/`lib` | hanya `raw.githubusercontent.com/KillingMaster112/SCFT/main` dan `github.com/KillingMaster112/SCFT/releases/download/bin-v1`; tidak ada `api.ipify.org` atau host lain |
| Aset rilis | kedua tarball + `install.sh` di `main` → HTTP 200 (sha `install.sh` remote = lokal `fce42496…caae8e`) |
| Endpoint TLS 443 (HTTP/1.1) | `/vless`, `/vmess`, `/trojan`, `/ssh` → `101 Switching Protocols` |
| `http://syd.lelet.us.ci/` | `SCFT OK` |
| Dropbear 143 | banner `SSH-2.0-dropbear_2022.83` |
| `xray run -test` | `Configuration OK` (hanya warning `freedom.domainStrategy` deprecated) |
| `scft link uji30` | akun, pass, UUID, expiry + SSH/WS/UDPGW/ZIVPN/VOICE/VMess/VLESS/Trojan keluar lengkap |
| `scft-expire.timer` | aktif (18:00 WIB), satu-satunya timer SCFT |
| Sisa 1FORCR | tidak ada unit/berkas/aturan yang tersisa |

### Kendala / catatan yang masih ada

- Sertifikat TLS memakai Let's Encrypt lewat `certbot` (`certbot.timer` aktif). ACME dan DNS tetap butuh jaringan luar — hanya berlaku untuk penerbitan sertifikat, bukan untuk unduhan bahan instalasi.
- Bundel APT offline `scft-deps-noble-amd64.tar.gz` hanya untuk Ubuntu 24.04 amd64. Di distro lain `install.sh` jatuh ke `apt-get` daring.
- Uji klien VPN nyata (v2rayN/HTTP Injector) end-to-end lewat TLS domain belum dilakukan; verifikasi baru sampai `101` + config OK.
- ZiVPN dan udp-custom baru terbukti bind port dan `active`, belum uji forward byte nyata.
- `lib/scft.py` diuji di Python 3.12 (Ubuntu 24.04) saja.

## Belum dibuktikan

- Uji klien nyata (v2rayN/HTTP Injector) end-to-end lewat TLS domain & sertifikat Let's Encrypt.
- Uji chroot tanpa jaringan seperti VVPS.
- ZiVPN balas koneksi klien nyata dan udp-custom forwarding byte nyata (baru bind port & active).
- Aplikasi `lib/scft.py` dengan Python 3.11 (hanya diuji di 3.12 Ubuntu 24.04).