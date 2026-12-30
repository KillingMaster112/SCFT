## 1.4 — port vendor SC 1FORCR NEXUS V.1FSC.234

Sumber: payload vendor V.1FSC.225 → V.1FSC.234 (diff 179 hunk, +1982/−456; rincian di
`docs/PROVENANCE.md`).

- **VLESS terenkripsi `/vless-enc`** (vendor V.1FSC.228): inbound Xray `vless` dengan `decryption`
  `mlkem768x25519plus` (WS di 127.0.0.1:10008, dilayani nginx 80/443). Kunci dibuat sekali lewat
  `xray vlessenc` (blok X25519) → `/etc/scft/vlessenc.json` (mode 600). Kartu akun menambah baris
  `PATH ENC`, `ENC KEY`, dan dua link `ENC TLS` / `ENC Non-TLS` ber-`encryption=<kunci klien>`.
  `scft vlessenc on|off|status`; menu Layanan → opsi 3. Aktif default; `scft render` menjalankan
  `xray run -test` dan mematikannya sendiri bila biner Xray tidak mendukung, agar protokol lain
  tidak ikut mati.
- **Outbound "Auto" ala vendor**: TCP `domainStrategy: UseIP` + `sockopt.happyEyeballs`
  (`prioritizeIPv6=false`, `interleave=1`, `tryDelayMs=250`, `maxConcurrentTry=2`), outbound
  `direct-udp` (`UseIPv4v6`) untuk rule `network: udp`; rule blokir CIDR privat tetap pertama.
- **certbot webroot**: nginx melayani `/.well-known/acme-challenge/` dari `/var/www/html`; `scft
  set-domain` menerbitkan sertifikat LE domain baru lewat webroot (fallback standalone) lalu
  me-render ulang, dan installer mencoba webroot dulu sebelum standalone.
- Tidak diadopsi (tidak relevan untuk SCFT): bot panel/order, quota renew berbayar, alur NS
  interaktif, kolom `owner_telegram_chat_id`, endpoint `/vps/seal/vless-encryption` (kunci klien
  sudah ada di kartu akun).
- Uji: 9 unit test (`tests/`), `xray -test` OK, e2e klien Xray terenkripsi lewat nginx 80/443.

## SlowDNS: unit parity vendor (tier RAM/vCPU) — final

- `scft dnstt` kini menulis drop-in `scft-dnstt.service.d/10-parity.conf` berisi ExecStart +
  Environment + sandbox yang sama dengan unit vendor SC 1FORCR untuk VPS ini:
  `-mtu 1232 -record-queue <tier>`, `GOMEMLIMIT`, `SLOWDNS_KCP_WINDOW`, `SLOWDNS_KCP_INTERVAL=10`,
  `SLOWDNS_KCP_ACK_NODELAY=0`, `GOMAXPROCS=<semua core>`, `GOGC`, `SLOWDNS_XQ=1`,
  `SLOWDNS_UDP_BATCH=16`, `SLOWDNS_APP_LOCK=off`, `SLOWDNS_SESSION_SOCKET`, `MemoryMax`,
  `TasksMax=64`, `LimitNOFILE=8192`, `NoNewPrivileges`, `ProtectSystem=strict`, `ProtectHome`,
  `PrivateTmp/Devices`, `ProtectKernel*`, `RestrictAddressFamilies`, `RestartSec=3`,
  `After/Wants=network-online.target`.
- Tier (`dnstt_tuning()`): RAM >= 3,6 GB & >= 4 vCPU → 768M / KCP 4096 / antrean 2048 / GOGC 200;
  RAM >= 1,8 GB & >= 2 vCPU → 512M / KCP 3072 / antrean 1024 / GOGC 150; selain itu
  192M / KCP 2048 / antrean 512 / GOGC 100. GOMEMLIMIT = 75% MemoryMax.
- Yang sengaja beda dari vendor: `SLOWDNS_APP_LOCK=off` (klien dnstt apa pun diterima) dan
  tidak ada `-routes-file` (SCFT pakai router sendiri di 11433). `zz-applock-off.conf` tetap ditulis.
- Catatan kecepatan: router Python dan dropbear bukan botol (4,7–4,8 MB/s lokal); jalur DNS
  yang menentukan. Dari VPS, resolver 8.8.8.8 / 9.9.9.9 ~385–390 KB/s, 1.1.1.1 ~89–148 KB/s.

## 1.3 — dasbor & bot gaya 1FORCR NEXUS
- `lib/menu.py`: banner gradasi (▄/▀, teks di atas latar), bingkai sudut bulat dengan judul `[ X ]`, bar pemakaian per-klasifikasi (CPU/RAM/DISK/TODAY/MONTH/SPEED), panel SERVICES ringkas berstatus ●ON/●OFF, panel NETWORK (IP, ISP, CITY, DOMAIN, NS, BOT) dan AKUN VPN; MAIN MENU 3 kolom + `[M]`/`[X]`. Lebar mengikuti terminal (46–100 kolom) dan menyusutkan panel status saat tinggi layar terbatas.
- `lib/bot.py`: /start jadi beranda bergaya blockquote (judul `SC NEXUS`, sapa + tanggal WIB, PROFIL, AKUN VPN SAYA dengan bar 10 kotak ▰▱ yang ditebalkan bila sisa < 3 hari, INFO SERVER), tombol inline 2 kolom berwarna (primary/success) sesuai gaya bot vendor, /list jadi kartu per-akun, tambah /server.
- Login SSH tidak lagi membuka menu otomatis: `/etc/profile.d/scft-menu-hint.sh` hanya mencetak satu baris petunjuk, menu dibuka dengan mengetik `menu`. Installer menghapus sisa auto-menu vendor (`sc-1forcr-auto-menu`) di `.bashrc`/`.bash_profile`.
- `lib/traffic.py`: catat juga pemakaian harian (`days`, 14 hari) di samping bulanan; menu menampilkan TODAY.
- SlowDNS: kunci aplikasi (`SLOWDNS_APP_LOCK=on` dari drop-in parity) dimatikan. `scft dnstt` menulis
  `scft-dnstt.service.d/zz-applock-off.conf` (`SLOWDNS_APP_LOCK=off`) sehingga semua klien dnstt diterima,
  bukan hanya 1FTunnel.
- `lib/menu.py` verifikasi ulang: 2 vCPU · RAM total, uptime, load average, `scft` CLI dipakai untuk aksi (tanpa panggilan lisensi apa pun).

## 1FTunnel 0.7.26 (152) — SlowDNS VLESS
- Kartu CLI dan Telegram menampilkan `Tipe DNS : 1FT5` (TXT) jika NS dan pubkey tersedia. Pilih di aplikasi setelah impor; link VLESS tidak mengatur tipe DNS.

## SlowDNS router dua protokol
- `lib/slowdns_route.py` (systemd `scft-dnstt-route`, 127.0.0.1:11433): stream dnstt diawali `SSH-` -> dropbear :143, selain itu (HTTP/WebSocket) -> nginx :80. Satu NS domain melayani link SSH SlowDNS dan VLESS `slowdns=`.
- `scft dnstt` menulis dua unit (`scft-dnstt-route` + `scft-dnstt` -> router); `--disable` mematikan keduanya.
- Syarat publik: delegation NS `ns-<host>` harus ada (lelet.us.ci sudah ada) DAN UDP 53 inbound terbuka di security group; tanpa itu resolver publik gagal (`No Reachable Authority`).

# Changelog

## SlowDNS: bypass DNAT udp-custom untuk UDP 53

- Penyebab SlowDNS tidak pernah menjawab dari luar: service `scft-udpcustom` menyuntik
  `nft` DNAT `udp dport 1-65535 -> :36712` di PREROUTING setiap start, sehingga query DNS
  masuk ke udp-custom, bukan ke dnstt-server (port 53 lokal tetap jawab karena lewat `lo`).
- `scft dnstt` kini memanggil `udp53_bypass()`: rules `udp dport 53 return` di PREROUTING
  + drop-in `scft-udpcustom.service.d/10-slowdns.conf` (ExecStartPost) agar bypass tetap
  terpasang setelah udp-custom restart/boot.
- `/etc/iptables/rules.v4`: baris DNAT 36712 dihapus, ditambah RETURN untuk UDP 53.
- Peringatan "UDP 53 masih dipakai proses lain" tidak lagi muncul saat dnstt-server sendiri
  yang memegang port 53.

## v1.1.0 — 2026-12-28

- **Bot Telegram** (`lib/bot.py`, `scft-bot.service`): `/trial [jam]`, `/add`, `/list`, `/info`,
  `/renew`, `/del` + tombol inline; stdlib saja (long polling). Setup `scft bot --token T --admin ID`
  atau installer `--bot-token` / `--bot-admin`. Token di `/etc/scft/bot.json` (600).
  Tanpa admin terdaftar, `/start` pertama otomatis jadi admin.
- **Kartu akun gaya Satella** (`scft info/add/renew`, juga dikirim bot): header `╭━━〔 ... 〕`,
  MASA AKTIF (Dibuat/Berakhir/Sisa), VLESS DETAILS, 7 VLESS URL + SlowDNS, SLOWDNS, HOST
  INFORMATION (kota/ISP dari cache `scft geo`), PORTS, footer bot.
- **Transport baru** (nyata, teruji): VLESS gRPC (`/vless-grpc`), HTTPUpgrade (`/upvless`),
  XHTTP (`/xhvless`) di 80/443; nginx mendengar TLS 443/8443/2053/2083/2087/2096 dan
  non-TLS 80/8080/2052/2086/2095.
- Masa aktif per menit (`created_at`/`expires_at` di `accounts.json`), `scft add NAMA --hours 1`;
  `scft-expire.timer` tiap 5 menit.
- Perintah baru: `scft bot`, `scft dnstt --ns`, `scft geo`, `scft set-ns-domain`;
  `scft init --ns-domain`.
- **Dasbor SC NEXUS v1.1**: panel NETWORK menampilkan NS SlowDNS + status ●ON/●OFF dan bot
  Telegram; SERVICES menambah DNSTT; `[04]` jadi "Domain & SlowDNS" (ubah domain, ubah NS,
  aktifkan/restart/matikan dnstt); INFO & CEK PORT menampilkan 53/udp, NS, dan pubkey;
  parsing port diperbaiki agar port UDP (53, 5667, 36712) ikut terbaca.
- **Menu `[09] Bot Telegram`**: bind/ganti token (getpass), tambah admin chat id, start/restart/stop, log, unbind — jadi bot tak perlu lagi dikonfigurasi lewat CLI. Status bot di panel NETWORK.
- Kartu akun: nilai copyable di-monospace (`<code>`) saat dikirim bot (parse_mode HTML, chunk per
  baris, escape `&`), plus link `OneRing (1FTunnel)` dan label `SlowDNS (1FTunnel)` mengikuti
  format kartu acuan.
- SlowDNS label hi-lite: `scft dnstt --ns ns-syd.lelet.us.ci` menyiapkan kunci, unit
  `scft-dnstt.service`, dan seksi SLOWDNS di kartu akun.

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
