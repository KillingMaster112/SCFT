# Komponen pihak ketiga

Tidak ada berkas lisensi redistribusi dari vendor utama (SC 1FORCR NEXUS) yang ditemukan.
Binary pihak ketiga yang diunduh installer vendor dan akan di-host sebagai aset rilis:

| Komponen | Versi | Ukuran | Sumber | Izin |
|---|---|---|---|---|
| Xray-core | 26.11.9 | 9.604.808 | XTLS/Xray-core | MPL-2.0 |
| Dropbear | 2022.83 | 168.040 | mkj/dropbear | MIT |
| badvpn-udpgw | — | 520.496 | ambrop72/badvpn | BSD/GPL-like (ikuti repo) |
| zivpn | tag `udp-zivpn_1.4.9` | 11.329.536 | zahidbd2/udp-zivpn | tidak dicantumkan |
| udp-custom | — | 4.782.592 | http-custom/udp-custom | tidak dicantumkan |
| dnstt-server | `DNSTT_VERSION` (lihat payload) | 128.784? | server bot vendor (dipin hash di payload) | tidak dicantumkan |
| Node.js | 22.x | ±30 MB | nodejs.org | MIT |
| modul npm | dotenv 16.x, express 4.21.x, ws 8.18.x, sqlite3 5.1.7 | 21 MB | registry npm | MIT/BSD |

Status izin redistribusi vendor utama: **belum ditemukan** — payload adalah perangkat lunak
berbayar berlisensi (lease Ed25519). Repo ini hanya menyalin apa yang installer vendor unduh sendiri.
