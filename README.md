# SCFT — SSH & VPN server dari GitHub, tanpa lisensi

SCFT adalah installer + pengelola server SSH/WebSocket + Xray (VMess/VLESS/Trojan) + UDP
(ZiVPN, udp-custom, badvpn-udpgw) + SlowDNS (dnstt) yang **seluruh asetnya diunduh dari repo
GitHub ini saja**. Tidak ada lisensi, tidak ada masa berlaku, tidak ada timer yang memanggil
server vendor, dan tidak ada URL pihak ketiga saat pemasangan.

```
curl -fsSL https://raw.githubusercontent.com/KillingMaster112/SCFT/main/install.sh | bash -s -- \
    --domain vpn.contoh.com --ns-domain ns.vpn.contoh.com
```

Tanpa argumen: `bash install.sh` → pakai self-signed, SlowDNS nonaktif.

## Isi repo

| Berkas | Fungsi |
|---|---|
| `install.sh` | installer 9 langkah: cek sistem → dependensi → aset → sertifikat/kunci → unit systemd → config → TLS → start → ringkasan |
| `lib/scft.py` | pengelola akun + penulis config xray/nginx/zivpn/udp-custom/banner |
| `lib/sshws.py` | mux WebSocket → TCP dropbear (stdlib Python, tanpa dependensi) |
| `lib/menu.py` | menu terminal **SC NEXUS** (`/usr/local/sbin/menu`): dasbor + kelola akun/layanan/backup |
| `lib/traffic.py` | sampler trafik bulanan lokal ke `/var/lib/scft/traffic.json` (systemd timer) |
| `lib/bot.py` | bot Telegram SCFT (`scft-bot.service`, stdlib saja, long polling): `/trial /add /list /info /renew /del` |
| `systemd/scft-traffic.*` | unit sampler trafik (tiap 60 detik, tanpa jaringan) |
| `etc/profile.d/scft-menu-hint.sh` | saat login SSH root hanya mencetak petunjuk; menu dibuka manual dengan mengetik `menu` |
| release `bin-v1` | `scft-bin-v1.tar.gz` (biner + lib) dan `scft-deps-noble-amd64.tar.gz` (paket APT offline) |
| `docs/PROVENANCE.md`, `docs/DEPENDENCIES.md` | asal-usul biner & peta dependensi |
| `THIRD_PARTY.md` | lisensi pihak ketiga (tidak ada lisensi SCFT yang perlu diaktivasi) |

## Opsi installer

- `--domain D` — domain utama; sertifikat Let's Encrypt via `certbot --standalone` (gagal → self-signed)
- `--ns-domain N` — NS domain SlowDNS/dnstt; installer membuat kunci dnstt dan mengaktifkan `scft-dnstt`
  (melepas stub `systemd-resolved` bila memegang UDP 53)
- `--email E` — email certbot (default `admin@D`)
- `--self-signed` — paksa self-signed (lewati certbot)
- `--bot-token T` — token BotFather; bot Telegram langsung aktif (lihat bagian Bot Telegram)
- `--bot-admin ID` — chat ID admin (boleh diulang); bila kosong, `/start` pertama jadi admin

## Port & protokol

| Layanan | Port | Keterangan |
|---|---|---|
| SSH dropbear | 143 (langsung), 109 (lokal) | 109 hanya backend WS |
| SSH-WS | 80 & 443 path `/ssh`, atau langsung 8880 | WS polos di 8880 |
| Xray | 80/443 path `/vless` `/vmess` `/trojan` | WS di 80, WSS (TLS 1.2/1.3) di 443 |
| Xray gRPC | 443 `/vless-grpc` | serviceName `vless-grpc`, TLS + h2 |
| Xray HTTPUpgrade | 80/443 `/upvless` | upgrade via nginx |
| Xray XHTTP | 80/443 `/xhvless` | mode auto |
| Xray VLESS encryption | 80/443 `/vless-enc` | WS + `encryption=mlkem768x25519plus…` (tanpa TLS pun aman); on/off: `scft vlessenc` |
| nginx TLS | 443, 8443, 2053, 2083, 2087, 2096 | semua path Xray/SSH-WS ikut terbuka |
| nginx non-TLS | 80, 8080, 2052, 2086, 2095 | 8880 & 2082 tetap milik ssh-ws langsung |
| badvpn-udpgw | 127.0.0.1:7300 | forward UDP via SSH |
| ZiVPN | UDP 5667 | auth password |
| udp-custom | UDP 36712 | auth password |
| SlowDNS dnstt | UDP 53 | aktif bila `--ns-domain` diisi |

Backend Xray (`10001` vless, `10002` vmess, `10003` trojan, `10011` vless-grpc, `10012`
vless-httpupgrade, `10013` vless-xhttp, `10008` vless-enc) hanya mendengar di 127.0.0.1 dan
dipasang di belakang nginx. Tidak ada GeoIP: routing blokir CIDR privat ditulis langsung.

## VLESS terenkripsi (`/vless-enc`)

Inbound VLESS dengan **VLESS Encryption** Xray (`mlkem768x25519plus`): payload diamankan
sendiri oleh protokol, jadi tetap aman di WS polos port 80. Pasangan kunci dibuat sekali dengan
`xray vlessenc` (blok X25519) dan disimpan di `/etc/scft/vlessenc.json` (mode 600); kunci klien
yang dipakai di link ada di baris `ENC KEY` kartu akun. Inbound ini aktif default selama biner
Xray mendukungnya; kalau `xray -test` gagal, `scft render` mematikannya otomatis supaya
protokol lain tidak ikut mati.

```
scft vlessenc status   # tampilkan status + kunci klien
scft vlessenc off      # lepas inbound /vless-enc (nginx ikut bersih)
scft vlessenc on       # aktifkan lagi
```

Kartu akun (`scft info NAMA` / `/info` bot) menambah dua link: `ENC TLS` (443, wss) dan
`ENC Non-TLS` (80, ws), keduanya membawa `encryption=<kunci klien>`. Klien harus memakai inti
Xray yang mendukung VLESS Encryption; akun VLESS biasa (tanpa kunci) ditolak di inbound ini.

## Kelola akun

```
scft add budi 30        # buat akun 30 hari (password & UUID acak)
scft add siti 7 --password rahasia
scft add trial1 --hours 1   # akun 1 jam (trial)
scft list               # tabel akun
scft info budi          # kartu akun gaya Satella (masa aktif, VLESS details, URL, ports)
scft renew budi 30      # perpanjang dari hari ini
scft del budi           # hapus akun + user sistem
scft expire             # kunci akun lewat masa aktif (usermod -L, keluarkan dari xray)
scft render             # tulis ulang semua config + banner
scft set-domain vpn2.contoh.com   # ganti domain + terbitkan sertifikat LE (webroot)
scft vlessenc on|off|status       # inbound VLESS terenkripsi /vless-enc
```

`scft-expire.timer` berjalan tiap 5 menit: akun lewat `expires_at` dikunci di `/etc/shadow` dan
dihapus dari daftar klien Xray; `scft renew` membukanya kembali.

Semua data ada di `/etc/scft/accounts.json` (mode 600). `scft` tidak memanggil jaringan, kecuali
`scft geo` (sekali, cache kota/ISP di `accounts.json`), `scft bot` (getMe Telegram), dan
`scft set-domain` (certbot webroot: `/.well-known/acme-challenge/` dilayani nginx dari
`/var/www/html`, jadi nginx tidak perlu berhenti).

## Bot Telegram

```
scft bot --token 123456:ABC... --admin 987654321   # aktifkan (systemd scft-bot)
scft bot --disable                                  # matikan
```

Atau lewat installer: `bash install.sh --domain D --bot-token T --bot-admin ID`.
Tanpa `--admin`, `/start` pertama dari chat mana pun langsung didaftarkan sebagai admin
(sebaiknya dilakukan pemilik bot segera setelah bot dibuat). Token & admin disimpan di
`/etc/scft/bot.json` (mode 600).

`[09] Bot Telegram` di menu dasbor untuk bind: token @BotFather (input tersembunyi), admin chat id,
start/restart/stop, log, dan unbind. Status bot (username + ●ON/OFF) tampil di panel `NETWORK`.

Perintah: `/trial [jam]` (akun `trial####`, default 1 jam), `/add NAMA [HARI]`, `/list`, `/link [NAMA]`
(alias `/info`, tanpa NAMA = akun terbaru),
`/info NAMA`, `/renew NAMA [HARI]`, `/del NAMA`; tombol inline untuk Trial/Daftar/Bantuan.
Kartu dikirim dengan parse_mode HTML: setiap nilai yang bisa di-copy (REMARKS, HOST, port, UUID,
path/service, NS, Pubkey, semua link vless://) dibungkus `<code>` sehingga tampil monospace dan
tap-to-copy di Telegram; teks tetap dibagi per baris (chunk_html) agar tag tak terpotong.

Bot memakai stdlib Python saja (tanpa dependensi) dan mengirim kartu akun yang sama dengan
`scft info`.

## Menu SC NEXUS

```
menu            # dasbor + menu interaktif (diketik manual; login SSH tidak membukanya)
```

Dasbor meniru tampilan SC 1FORCR NEXUS, seluruh angkanya lokal:

- `[ SERVER ]` OS, kernel, CPU (dari `/proc/stat`), RAM, disk, uptime
- `[ NETWORK ]` domain, NS SlowDNS (+status ●ON/●OFF), bot Telegram, IP lokal, antarmuka, host
- `[ TRAFFIC ]` total bulan berjalan (sampler `scft-traffic.timer`) + kecepatan sesaat
- `[ SERVICES ]` status `ssh`, `scft-dropbear`, `scft-sshws`, `scft-xray`, `scft-udpgw`, `scft-zivpn`, `scft-udpcustom`, `nginx`, `scft-dnstt`
- `[ ACCOUNTS ]` total/aktif/expired + rincian per protokol
- `[ MAIN MENU ]` 01 akun · 02 layanan · 03 backup/restore · 04 domain & SlowDNS · 05 monitor user · 06 tools · 07 service on/off · 08 cek port · 09 bot Telegram

Layout menyesuaikan ukuran terminal: dua kolom (≥84 kolom), panel bertumpuk, atau satu panel
status + menu untuk layar pendek. Tidak ada timer lisensi, tidak ada panggilan keluar.

## SlowDNS (dnstt)

```
scft dnstt --ns ns-syd.lelet.us.ci   # buat kunci (bila belum), tulis unit, aktifkan, set NS domain
scft dnstt --disable                  # matikan
```

Perintah ini idempoten: kunci `dnstt.key`/`dnstt.pub` dipakai ulang, `scft-dnstt.service`
ditulis ulang, lalu status diverifikasi. Selain unit, `scft dnstt` menulis drop-in parity
`scft-dnstt.service.d/10-parity.conf` yang menyamakan ExecStart, Environment, dan sandbox dengan
unit vendor SC 1FORCR untuk VPS ini (nilai tier dihitung dari RAM/vCPU: `-mtu 1232`,
`-record-queue`, `GOMEMLIMIT`, `SLOWDNS_KCP_WINDOW/INTERVAL/ACK_NODELAY`, `GOMAXPROCS`,
`GOGC`, `SLOWDNS_XQ=1`, `SLOWDNS_UDP_BATCH=16`, `MemoryMax`, `TasksMax`, `LimitNOFILE`,
`NoNewPrivileges`, `ProtectSystem=strict`, `After/Wants=network-online.target`, `RestartSec=3`).
Yang sengaja beda: `SLOWDNS_APP_LOCK=off` — tidak ada kunci aplikasi: `scft dnstt` juga menulis
drop-in `scft-dnstt.service.d/zz-applock-off.conf` (`SLOWDNS_APP_LOCK=off`), jadi server
menerima semua klien dnstt — 1FTunnel lama/baru maupun klien dnstt lain — dan drop-in lain
yang mencoba menyalakan `SLOWDNS_APP_LOCK=on` tetap kalah; tidak ada `-routes-file` karena SCFT
memakai router sendiri (`127.0.0.1:11433`). Setelah aktif, kartu akun menampilkan seksi `SLOWDNS`
(NS, Pubkey, dan Tipe DNS) dan link `SlowDNS (1FTunnel)`. Dasbor SC NEXUS menampilkan NS domain di panel
`NETWORK`, `INFO & CEK PORT` (baris 53/udp), dan menu `[04] Domain & SlowDNS`.

Syarat agar SlowDNS bisa dipakai dari luar (bukan diatur SCFT):

1. **Delegasi DNS**: `ns-syd.lelet.us.ci` harus punya NS record yang menunjuk ke server ini
   (di Cloudflare: NS record `ns-syd` → `ns-syd.lelet.us.ci`, plus A record
   `ns-syd.lelet.us.ci` → IP publik VPS sebagai glue).
2. **Port UDP 53 terbuka** ke IP publik VPS di firewall/security group.
3. Pubkey dan NS domain dari kartu akun dimasukkan ke aplikasi klien SlowDNS (bot/Satella-style
   client mendukung parameter `slowdns=` dan `slowdnskey=`).

### 1FTunnel 0.7.26 (152) — VLESS lewat SlowDNS

1. Impor link **SlowDNS (1FTunnel)**, bukan link OneRing. Untuk profil yang sudah diimpor, langsung buka **Edit**.
2. Di **Transport SlowDNS → Tipe DNS**, pilih **1FT5** (TXT). Biarkan **DNS resolver** di `auto`. Simpan dan sambungkan.
3. Pertahankan WebSocket tanpa TLS, port 80, path `/vless` dan Host dari link. Pastikan log menunjukkan transport SlowDNS tersambung, lalu uji akses internet melalui Xray.

Impor link VLESS versi ini mengisi NS dan kunci publik, tetapi mengatur tipe DNS ke **Otomatis**.
Dengan resolver otomatis, klien dapat mencoba `1F` (SVCB) lebih dulu. Server dnstt SCFT yang diuji
menjawab SVCB dengan `NXDOMAIN` dan menerima TXT. Pilih ulang `1FT5` jika mengimpor ulang link.
Status transport saja belum membuktikan autentikasi VLESS berhasil.

## Berkas penting

- `/etc/scft/` — `accounts.json`, `banner`, `tls/{cert,key}.pem`, `zivpn/`, `dnstt.key|pub`, kunci host dropbear
- `/usr/local/lib/scft/{bin,lib}/` — biner & pustaka terpin
- `/usr/local/etc/scft/xray.json` — config Xray
- `/etc/nginx/conf.d/scft.conf` — site nginx (HTTP 80 + HTTPS 443)
- `/opt/scft/udp/` — udp-custom + `config.json`
- unit: `scft-{dropbear,sshws,xray,udpgw,zivpn,udpcustom,dnstt,bot}.service`, `scft-expire.timer`
- `/etc/scft/bot.json` — token & admin bot Telegram (600)

## Tanpa lisensi / tanpa expiry

- Tidak ada token, lease, atau `license-guard`; semua fitur menyala lokal.
- Tidak ada `pull-update`, `god-update`, `online-notify`, atau callback vendor.
- Satu-satunya lalu lintas keluar saat instalasi: download dari `github.com` /
  `raw.githubusercontent.com` (aset, `install.sh`, `lib/*.py`) dan — bila `--domain` —
  Let's Encrypt untuk sertifikat.
- Saat berjalan: bot Telegram (hanya jika diaktifkan) dan lookup `scft geo` (sekali, opsional).

## Asal-usul biner (v1.0.0, rilis `bin-v1`)

| Biner | Sumber |
|---|---|
| `xray` | rilis Xray 26.11.9 (x86_64) yang sama dengan paket SC 1FORCR terpasang |
| `dropbear`, `dropbearkey` | 2022.83 |
| `badvpn-udpgw` | build badvpn (520.496 B) |
| `zivpn` | 1.4.9 |
| `udp-custom` | dari paket SC |
| `dnstt-server` | dibangun dari sumber `https://github.com/Mygod/dnstt` commit `17aa1fe` (Go 1.27) |
| `lib/*.so` | libgmp, libtomcrypt, libtommath, libz (Ubuntu 24.04 x86_64) |

Detail & sha256: `docs/PROVENANCE.md`. Paket APT offline berasal dari cache paket Ubuntu 24.04
yang sama dengan yang dipakai ScDim (`scft-deps-noble-amd64.tar.gz`).

## Riwayat awal (v0.1)

Versi 0.1 hanya mencatat provenance installer vendor 1FORCR NEXUS:
`nexus-installer.sh` (`https://autosc.1forcrkuota.com/i`, sha256 `718cfc47…69d19f6`) dan
`setup-autoscript-compat.sh` (sha256 `d647620f…c942e051be`). Catatan lengkap ada di
`docs/PROVENANCE.md`.
