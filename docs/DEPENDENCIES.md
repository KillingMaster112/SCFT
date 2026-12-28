# Peta dependensi luar (payload `setup-autoscript-compat.sh`)

Dihitung dari 54.728 baris payload (2.299.330 byte). Kolom "rencana" adalah target tahap berikutnya:
setiap baris harus jadi unduhan GitHub atau dinyatakan sebagai pengecualian.

## Binary & runtime (wajib dimirror)

| Unduhan | Sumber saat ini | Rencana |
|---|---|---|
| Xray-core | `api.github.com/repos/XTLS/Xray-core/releases/latest` → `github.com/XTLS/Xray-core/releases/download/<ver>/Xray-linux-64.zip`, dengan cermin `ghproxy.net`, `ghfast.top`, `gh.llkk.cc`, `gh-proxy.com` | pin versi (26.11.9) + arsip di aset rilis; buang semua cermin |
| dropbear | `matt.ucc.asn.au/dropbear/releases/dropbear-<ver>.tar.bz2`, `archive.ubuntu.com/.../dropbear_<ver>.orig.tar.bz2`, `deb.debian.org/...`, `github.com/mkj/dropbear/releases/...` | satu arsip sumber di aset rilis |
| badvpn-udpgw | `git clone https://github.com/ambrop72/badvpn.git` lalu kompilasi | binary jadi (`badvpn-udpgw` 520.496 byte) di aset rilis |
| ZIVPN | `github.com/zahidbd2/udp-zivpn/releases/download/udp-zivpn_1.4.9/udp-zivpn-linux-<arch>` | aset rilis + `ZIVPN_BIN_URL` (knob env sudah ada) |
| udp-custom | `raw.github.com/http-custom/udp-custom/main/bin/udp-custom-linux-amd64` | aset rilis + `UDPCUSTOM_BIN_URL` |
| dnstt-server | unduh berkas `.gz` dari server bot memakai `X-SC-Key`, hash dipin `DNSTT_PREBUILT_SHA256_*` | aset rilis + `SLOWDNS_BIN_URL` + `SLOWDNS_BIN_SHA256` |
| Node.js | `deb.nodesource.com/setup_22.x` + APT, fallback `nodejs.org/dist/latest-v22.x` | arsip resmi Node 22 (linux-x64/arm64) di aset rilis |
| modul npm | registry npm: `dotenv`, `express`, `ws`, `sqlite3@5.1.7` | `node_modules` siap pakai (21 MB) di aset rilis |
| sqlite3 native | `prebuild-install -r napi` → GitHub rilis `TryGhost/node-sqlite3` | prebuild napi (`node_sqlite3.node`) di dalam arsip `node_modules` |
| summary API | `SUMMARY_API_SETUP_URL` (server vendor) | salin skrip ke aset rilis + knob env sudah ada |

## Paket APT (Ubuntu 24.04 amd64)

`apt-get install` dipanggil untuk nginx, haproxy, certbot, build-essential, gcc, g++, make,
python3, python3-setuptools, libsqlite3-dev, pkg-config, sqlite3, curl, wget, screen, cron, jq,
unzip, bzip2, dnsutils, iptables-persistent (dll). Rencana: gagas `setup-deps` berisi `.deb` +
`Packages`, dipasang lewat repo APT lokal (`-o Dir::Etc::sourcelist=...`), sama seperti VVPS.

## Host yang harus dihapus/dipin

| Host | Jumlah | Fungsi | Rencana |
|---|---|---|---|
| `autosc.1forcrkuota.com` | 6 | license activate, payload, update, summary API | **pengecualian** untuk license; payload/update dipin |
| `installer.1forcrkuota.com` | — | fallback cermin vendor | pengecualian license |
| `api.ipify.org`, `ipv4.icanhazip.com`, `ifconfig.me`, `ipinfo.io`, `checkip.amazonaws.com`, `1.1.1.1/cdn-cgi/trace` | 25 | deteksi IP publik | ganti ke metadata cloud + `ip route` (seperti VVPS) |
| `dns.google`, `cloudflare-dns.com` | 2 | cek TXT wildcard (DoH) | tidak dipakai saat `WILDCARD_ENABLE=0`; biarkan |
| `api.telegram.org`, `t.me`, `wa.me` | 14 | notifikasi bot vendor | nonaktifkan (`TELEGRAM_BOT_TOKEN` kosong, `sc-1forcr-online-notify` dimatikan) |
| `api-gopay.sawargipay.cloud`, `v1-gateway.autogopay.site` | 2 | fitur pembayaran panel | fitur panel, bukan installer |
| `android.googleapis.com` | 2 | attestation kunci (fitur panel) | fitur panel |
| `www.youtube.com/generate_204` | 2 | tes konektivitas | tidak perlu saat install |
| `github.com`, `raw.github.com`, `github.com/XTLS/Xray-install` | 8 | unduhan | dipin ke repo ini |
