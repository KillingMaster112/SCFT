# Changelog

## v1.0.1 — 2026-12-28

- Menu terminal **SC NEXUS** (`lib/menu.py` → `/usr/local/sbin/menu`): dasbor ala SC 1FORCR NEXUS
  (SERVER / NETWORK / TRAFFIC / SERVICES / ACCOUNTS / MAIN MENU) + 8 submenu fungsional
  (akun, layanan, backup-restore, ganti domain, monitor user, tools, service on/off, cek port).
  Layout adaptif: dua kolom, bertumpuk, atau satu panel status untuk terminal pendek.
- `lib/traffic.py` + `scft-traffic.timer`: sampler trafik bulanan lokal ke `/var/lib/scft/traffic.json`.
- `/etc/profile.d/scft-auto-menu.sh`: menu terbuka otomatis saat login SSH root (`SCFT_MENU_OFF=1` melewati).
- `install.sh`: memasang menu, sampler, timer, dan hook profil.

## v1.0.0 — 2026-12-28

Rilis pertama yang bisa dipasang mandiri: seluruh aset dari repo ini, tanpa lisensi/expiry.

- `install.sh` 9 langkah: cek sistem, dependensi (bundle APT offline dari rilis `bin-v1`),
  aset biner (`scft-bin-v1.tar.gz`), sertifikat self-signed + kunci host dropbear, unit systemd,
  config xray/nginx/zivpn/udp-custom, Let's Encrypt opsional via certbot, start layanan, ringkasan.
- `lib/scft.py`: kelola akun (add/list/info/renew/del/expire), render config Xray
  (VLESS/VMess/Trojan WS), nginx (80/443), ZiVPN, udp-custom, banner. Data di `/etc/scft/accounts.json`.
- `lib/sshws.py`: mux WebSocket → backend dropbear (stdlib Python), listen 127.0.0.1:2082 dan :8880.
- SlowDNS dnstt: `--ns-domain` membuat kunci & unit `scft-dnstt` (UDP 53); installer mematikan
  stub `systemd-resolved` dan memindahkan `/etc/resolv.conf` bila port 53 dipakai.
- `scft-expire.timer`: kunci akun lewat expiry tiap jam (bukan lisensi).
- Aset rilis `bin-v1`: `scft-bin-v1.tar.gz` (23.513.938 B, sha256 `1366a2c5…b3da9`),
  `scft-deps-noble-amd64.tar.gz` (20.147.790 B, sha256 `91624145…65ef`).
- Diuji uji nyata di container Ubuntu 24.04 bersystemd: semua layanan `active`, SSH login (143),
  WS `/ssh` 101 + banner dropbear, WS `/vless` 101, `xray -test OK`, dnstt bind UDP 53,
  `scft expire` mengunci user di `/etc/shadow` dan mengeluarkannya dari Xray, `renew` memulihkan.

## v0.1.0 — 2026-12-28

- Pencatatan provenance vendor: bootstrap `nexus-installer.sh` + payload `setup-autoscript-compat.sh`
  (sha256 di `README.md`).
- Peta dependensi luar (`docs/DEPENDENCIES.md`): binary, runtime, paket APT, host pihak ketiga.
- Dokumen batasan: guard lease Ed25519 tidak bisa di-offline-kan (hanya berlaku pada SC vendor;
  SCFT tidak memakainya).
