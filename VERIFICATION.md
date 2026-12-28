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

## Belum dibuktikan

- Uji di VPS produksi `16.178.139.208` (baru di container; VPS itu masih menjalankan SC 1FORCR).
- Uji klien nyata (v2rayN/HTTP Injector) end-to-end lewat TLS domain & sertifikat Let's Encrypt.
- Uji chroot tanpa jaringan seperti VVPS.
- ZiVPN balas koneksi klien nyata dan udp-custom forwarding byte nyata (baru bind port & active).
- Aplikasi `lib/scft.py` dengan Python 3.11 (hanya diuji di 3.12 Ubuntu 24.04).
