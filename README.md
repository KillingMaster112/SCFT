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
| `systemd/scft-traffic.*` | unit sampler trafik (tiap 60 detik, tanpa jaringan) |
| `etc/profile.d/scft-auto-menu.sh` | buka menu otomatis saat login SSH root (lewati dengan `SCFT_MENU_OFF=1`) |
| release `bin-v1` | `scft-bin-v1.tar.gz` (biner + lib) dan `scft-deps-noble-amd64.tar.gz` (paket APT offline) |
| `docs/PROVENANCE.md`, `docs/DEPENDENCIES.md` | asal-usul biner & peta dependensi |
| `THIRD_PARTY.md` | lisensi pihak ketiga (tidak ada lisensi SCFT yang perlu diaktivasi) |

## Opsi installer

- `--domain D` — domain utama; sertifikat Let's Encrypt via `certbot --standalone` (gagal → self-signed)
- `--ns-domain N` — NS domain SlowDNS/dnstt; installer membuat kunci dnstt dan mengaktifkan `scft-dnstt`
  (melepas stub `systemd-resolved` bila memegang UDP 53)
- `--email E` — email certbot (default `admin@D`)
- `--self-signed` — paksa self-signed (lewati certbot)

## Port & protokol

| Layanan | Port | Keterangan |
|---|---|---|
| SSH dropbear | 143 (langsung), 109 (lokal) | 109 hanya backend WS |
| SSH-WS | 80 & 443 path `/ssh`, atau langsung 8880 | WS polos di 8880 |
| Xray | 80/443 path `/vless` `/vmess` `/trojan` | WS di 80, WSS (TLS 1.2/1.3) di 443 |
| badvpn-udpgw | 127.0.0.1:7300 | forward UDP via SSH |
| ZiVPN | UDP 5667 | auth password |
| udp-custom | UDP 36712 | auth password |
| SlowDNS dnstt | UDP 53 | aktif bila `--ns-domain` diisi |

Backend Xray (`10001` vless, `10002` vmess, `10003` trojan) hanya mendengar di 127.0.0.1 dan
dipasang di belakang nginx. Tidak ada GeoIP: routing blokir CIDR privat ditulis langsung.

## Kelola akun

```
scft add budi 30        # buat akun 30 hari (password & UUID acak)
scft add siti 7 --password rahasia
scft list               # tabel akun
scft info budi          # detail koneksi (SSH, WS, Xray, ZiVPN, Voice)
scft renew budi 30      # perpanjang dari hari ini
scft del budi           # hapus akun + user sistem
scft expire             # kunci akun lewat masa aktif (usermod -L, keluarkan dari xray)
scft render             # tulis ulang semua config + banner
scft set-domain vpn2.contoh.com
```

`scft-expire.timer` berjalan tiap jam: akun lewat tanggal `expiry` dikunci di `/etc/shadow` dan
dihapus dari daftar klien Xray; `scft renew` membukanya kembali.

Semua data ada di `/etc/scft/accounts.json` (mode 600). Tidak ada panggilan jaringan dari `scft`.

## Menu SC NEXUS

```
menu            # dasbor + menu interaktif (otomatis saat login SSH root)
```

Dasbor meniru tampilan SC 1FORCR NEXUS, seluruh angkanya lokal:

- `[ SERVER ]` OS, kernel, CPU (dari `/proc/stat`), RAM, disk, uptime
- `[ NETWORK ]` domain, IP lokal, antarmuka, host
- `[ TRAFFIC ]` total bulan berjalan (sampler `scft-traffic.timer`) + kecepatan sesaat
- `[ SERVICES ]` status `ssh`, `scft-dropbear`, `scft-sshws`, `scft-xray`, `scft-udpgw`, `scft-zivpn`, `scft-udpcustom`, `nginx`
- `[ ACCOUNTS ]` total/aktif/expired + rincian per protokol
- `[ MAIN MENU ]` 01 akun · 02 layanan · 03 backup/restore · 04 ganti domain · 05 monitor user · 06 tools · 07 service on/off · 08 cek port

Layout menyesuaikan ukuran terminal: dua kolom (≥84 kolom), panel bertumpuk, atau satu panel
status + menu untuk layar pendek. Tidak ada timer lisensi, tidak ada panggilan keluar.

## Berkas penting

- `/etc/scft/` — `accounts.json`, `banner`, `tls/{cert,key}.pem`, `zivpn/`, `dnstt.key|pub`, kunci host dropbear
- `/usr/local/lib/scft/{bin,lib}/` — biner & pustaka terpin
- `/usr/local/etc/scft/xray.json` — config Xray
- `/etc/nginx/conf.d/scft.conf` — site nginx (HTTP 80 + HTTPS 443)
- `/opt/scft/udp/` — udp-custom + `config.json`
- unit: `scft-{dropbear,sshws,xray,udpgw,zivpn,udpcustom,dnstt}.service`, `scft-expire.timer`

## Tanpa lisensi / tanpa expiry

- Tidak ada token, lease, atau `license-guard`; semua fitur menyala lokal.
- Tidak ada `pull-update`, `god-update`, `online-notify`, atau callback vendor.
- Satu-satunya lalu lintas keluar saat instalasi: download dari `github.com` /
  `raw.githubusercontent.com` (aset, `install.sh`, `lib/*.py`) dan — bila `--domain` —
  Let's Encrypt untuk sertifikat.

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
